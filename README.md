# TP2-DEV — FastAPI sur Kubernetes, supervisée avec Prometheus & Grafana

Projet DevOps 2026-2027 — *Plateforme collaborative et intégration continue* (Mme Siwar CHAABENE).
Sujets réalisés : **Kubernetes** (déploiement et gestion d'applications conteneurisées) et **Prometheus + Grafana** (supervision).

| Étudiant | Sujet | Dossiers principaux |
|---|---|---|
| Étudiant 1 | Kubernetes | `Dockerfile`, `k8s/` |
| Étudiant 2 | Prometheus + Grafana | `main.py` (métriques), `monitoring/` |

## 1. Architecture

```mermaid
flowchart LR
    U[Utilisateur / Swagger] -->|port-forward| SVC
    subgraph minikube
      subgraph ns_app[namespace fastapi-app]
        LG[load-generator] --> SVC[Service fastapi-service]
        SVC --> P1[Pod fastapi 1]
        SVC --> P2[Pod fastapi 2]
        SVC --> P3[Pod fastapi 3]
        HPA[HPA] -. ajuste les replicas .-> D[Deployment fastapi]
      end
      subgraph ns_mon[namespace monitoring]
        PROM[Prometheus] -->|scrape /metrics toutes les 15 s| P1
        PROM --> P2
        PROM --> P3
        PROM --> KSM[kube-state-metrics]
        PROM --> AM[Alertmanager]
        GRA[Grafana] -->|PromQL| PROM
      end
    end
    U -->|port-forward 3000| GRA
```

Flux de supervision : l'application expose `/metrics` (bibliothèque `prometheus-fastapi-instrumentator`) → un **ServiceMonitor** indique à Prometheus quel Service scraper → les règles **PrometheusRule** déclenchent des alertes → **Grafana** affiche le dashboard « FastAPI on Kubernetes ».

## 2. Contenu du dépôt

```
main.py                      Application FastAPI (+ /health, /metrics, /version, /error, /cpu)
requirements.txt             Dépendances de production (UTF-8)
requirements-dev.txt         + pytest, httpx
tests/test_main.py           Tests unitaires (pytest)
Dockerfile / .dockerignore   Image Docker (non-root, python:3.12-slim)
k8s/00-namespace.yaml        Namespace fastapi-app
k8s/10-deployment.yaml       Deployment : 3 replicas, probes, resources, RollingUpdate
k8s/20-service.yaml          Service NodePort (port nommé "http")
k8s/30-hpa.yaml              Autoscaling horizontal (CPU 50 %, 3 à 8 pods)
k8s/40-load-generator.yaml   Générateurs de trafic dans le cluster (normal + CPU)
monitoring/kube-prometheus-stack-values.yaml   Valeurs Helm (Prometheus, Grafana, Alertmanager)
monitoring/servicemonitor.yaml                 Cible de scraping
monitoring/prometheusrule.yaml                 3 alertes
monitoring/grafana-dashboard-configmap.yaml    Dashboard chargé automatiquement
monitoring/dashboards/fastapi-dashboard.json   Même dashboard, pour import manuel
.github/workflows/ci.yml     CI : tests + build Docker + smoke test
```

### Corrections apportées à l'application de départ
1. `main.py` redéfinissait `app = FastAPI()` après la route `/` : la route `/` renvoyait donc **404**. Corrigé (une seule instance `app`, doublon `ItemUpdate` supprimé).
2. `requirements.txt` était encodé en **UTF-16** : `pip install` échoue dans Docker. Converti en UTF-8.
3. Ajout de `/health` (probes Kubernetes), `/metrics` (Prometheus), `/version`, et de deux routes de démonstration : `/error` (HTTP 500) et `/cpu` (charge CPU).

## 3. Prérequis (Windows 10/11, PowerShell)

- Docker Desktop **démarré** (WSL2), avec au moins 6 Go de RAM disponibles
- `winget install Kubernetes.minikube`, `winget install Kubernetes.kubectl`, `winget install Helm.Helm`
- Git, Python 3.12
- **Rouvrir PowerShell** après les installations, puis vérifier : `docker version`, `minikube version`, `kubectl version --client`, `helm version`

> Dans PowerShell, utiliser `curl.exe` (et non `curl`, qui est un alias de `Invoke-WebRequest`).

## 4. Exécution pas à pas

### Étape 1 — Tester l'application en local
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
uvicorn main:app --host 0.0.0.0 --port 8008
```
Vérifier : http://localhost:8008/ , http://localhost:8008/docs , http://localhost:8008/metrics

### Étape 2 — Construire et tester l'image Docker
```powershell
docker build -t fastapi-app:1.0 .
docker run --rm -p 8008:8008 fastapi-app:1.0
```

### Étape 3 — Démarrer le cluster Kubernetes (minikube)
```powershell
minikube start --driver=docker --cpus=4 --memory=6144
minikube addons enable metrics-server
kubectl get nodes
minikube image load fastapi-app:1.0
```
> Si votre PC a moins de 8 Go de RAM : `--memory=4096 --cpus=2`.

### Étape 4 — Déployer l'application
```powershell
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/10-deployment.yaml
kubectl apply -f k8s/20-service.yaml
kubectl rollout status deployment/fastapi -n fastapi-app
kubectl get all -n fastapi-app
```
Accès (garder ce terminal ouvert) :
```powershell
kubectl port-forward svc/fastapi-service 8080:80 -n fastapi-app
```
→ http://localhost:8080/docs

Répartition de charge réelle (autre terminal, garder ouvert) :
```powershell
minikube service fastapi-service -n fastapi-app --url
```
Puis avec l'URL affichée (ex. `http://127.0.0.1:54321`) :
```powershell
1..8 | ForEach-Object { curl.exe -s "http://127.0.0.1:54321/greeting?name=k8s" }
```
Le champ `hostname` change d'un appel à l'autre : le Service répartit les requêtes entre les pods.
(`port-forward` colle à **un seul** pod, d'où l'usage de `minikube service` pour cette démonstration.)

### Étape 5 — Fonctionnalités Kubernetes à démontrer
```powershell
# a) Mise à l'échelle manuelle
kubectl scale deployment/fastapi --replicas=5 -n fastapi-app
kubectl get pods -n fastapi-app
kubectl scale deployment/fastapi --replicas=3 -n fastapi-app

# b) Auto-guérison : supprimer un pod, Kubernetes le recrée
kubectl get pods -n fastapi-app
kubectl delete pod <nom-d-un-pod> -n fastapi-app
kubectl get pods -n fastapi-app

# c) Mise à jour progressive (rolling update) vers la version 2.0
docker build --build-arg APP_VERSION=2.0 -t fastapi-app:2.0 .
minikube image load fastapi-app:2.0
kubectl set image deployment/fastapi fastapi=fastapi-app:2.0 -n fastapi-app
kubectl rollout status deployment/fastapi -n fastapi-app
kubectl rollout history deployment/fastapi -n fastapi-app
# vérifier la version : /version via l'URL de minikube service

# d) Mise à jour ratée + retour arrière (rollback)
kubectl set image deployment/fastapi fastapi=fastapi-app:does-not-exist -n fastapi-app
kubectl get pods -n fastapi-app          # ErrImagePull / ImagePullBackOff, anciens pods toujours Running
kubectl rollout undo deployment/fastapi -n fastapi-app
kubectl rollout status deployment/fastapi -n fastapi-app
```

### Étape 6 — Installer Prometheus + Grafana
```powershell
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack `
  --namespace monitoring --create-namespace `
  -f monitoring/kube-prometheus-stack-values.yaml
kubectl get pods -n monitoring        # attendre 3 à 5 min : tout doit être Running
```
Puis connecter l'application à la supervision :
```powershell
kubectl apply -f monitoring/servicemonitor.yaml
kubectl apply -f monitoring/prometheusrule.yaml
kubectl apply -f monitoring/grafana-dashboard-configmap.yaml
kubectl apply -f k8s/40-load-generator.yaml
```

### Étape 7 — Accéder aux interfaces (un terminal par commande)
```powershell
kubectl port-forward svc/monitoring-grafana 3000:80 -n monitoring
kubectl port-forward svc/monitoring-kube-prometheus-prometheus 9090:9090 -n monitoring
kubectl port-forward svc/monitoring-kube-prometheus-alertmanager 9093:9093 -n monitoring
```
- Grafana : http://localhost:3000 — identifiants `admin` / `admin123` → Dashboards → **FastAPI on Kubernetes**
- Prometheus : http://localhost:9090 → *Status → Targets* : `serviceMonitor/fastapi-app/fastapi-monitor/0` doit afficher **3/3 UP**
- Alertmanager : http://localhost:9093

Requêtes PromQL utiles (Prometheus → Graph) :
```
sum(rate(http_requests_total{namespace="fastapi-app"}[1m]))
sum by (pod) (rate(http_requests_total{namespace="fastapi-app"}[1m]))
histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{namespace="fastapi-app"}[1m])))
```

### Étape 8 — Démonstration des alertes
```powershell
# Alerte FastAPIHighErrorRate : 30 % des requêtes en erreur 500
kubectl set env deployment/load-generator ERROR_PERCENT=30 -n fastapi-app
# attendre ~2 min : Prometheus → Alerts : Inactive → Pending → Firing (visible aussi dans Alertmanager)
kubectl set env deployment/load-generator ERROR_PERCENT=0 -n fastapi-app

# Alerte FastAPIDown : plus aucun pod disponible
kubectl scale deployment/fastapi --replicas=0 -n fastapi-app
# attendre ~1-2 min : l'alerte passe à Firing
kubectl scale deployment/fastapi --replicas=3 -n fastapi-app
```

### Étape 9 — Autoscaling (HPA) observé dans Grafana
```powershell
kubectl apply -f k8s/30-hpa.yaml
kubectl get hpa -n fastapi-app -w                  # TARGETS peut afficher <unknown> ~1 min
kubectl scale deployment/load-cpu --replicas=1 -n fastapi-app    # lance la charge CPU
# Le nombre de pods monte (max 8). Observer le panneau « Replicas » et « CPU usage per pod » dans Grafana.
kubectl scale deployment/load-cpu --replicas=0 -n fastapi-app    # arrêt de la charge
# la redescente vers 3 pods prend environ 5 minutes (fenêtre de stabilisation)
```

### Étape 10 — Livraison
```powershell
git init
git add .
git commit -m "Projet DevOps : FastAPI sur Kubernetes + Prometheus/Grafana"
git branch -M main
git remote add origin https://github.com/<utilisateur>/<depot>.git
git push -u origin main
```
GitHub → *Settings → Collaborators → Add people* → inviter l'enseignante avec le rôle **Write** (GitLab : *Manage → Members* → rôle **Developer**).
Ne pas exécuter `minikube delete` avant la présentation (`minikube stop` suffit pour libérer les ressources).

## 5. Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `ImagePullBackOff` sur `fastapi-app:1.0` | Image absente de minikube | `minikube image load fastapi-app:1.0` puis `kubectl rollout restart deployment/fastapi -n fastapi-app` |
| Pods `Pending` | Mémoire/CPU insuffisants | Augmenter la RAM allouée à Docker Desktop, ou `minikube start --memory=...` |
| `no matches for kind "ServiceMonitor"` | Chart Helm pas encore installé | Terminer l'étape 6 (installation Helm) avant d'appliquer `monitoring/*.yaml` |
| Cible FastAPI absente de *Targets* | Label ou nom de port incorrect | `kubectl get servicemonitor -n fastapi-app`, `kubectl get endpoints fastapi-service -n fastapi-app` (port nommé `http`, label `app: fastapi`) |
| Grafana « No data » | Pas de trafic ou mauvaise plage de temps | Vérifier `kubectl get pods -n fastapi-app` (load-generator Running), plage « Last 30 minutes » |
| Dashboard absent de Grafana | Sidecar pas encore passé | Attendre 1 min, sinon *Dashboards → New → Import* et charger `monitoring/dashboards/fastapi-dashboard.json` |
| HPA `<unknown>` | metrics-server absent | `minikube addons enable metrics-server`, attendre 1-2 min |
| `port-forward` s'arrête | Le pod ciblé a été recréé | Relancer la commande |
| `minikube start` échoue | Docker Desktop arrêté | Démarrer Docker Desktop, puis `minikube delete` et relancer |
| `curl` renvoie une erreur PowerShell | Alias `curl` | Utiliser `curl.exe` |
