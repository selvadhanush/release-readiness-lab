#!/bin/bash
set -e

echo "============================================="
echo "Starting deployment of Checkout API Service..."
echo "Deployment Version: v2.4"
echo "============================================="

# Ensure namespace exists
echo "Checking namespace..."
kubectl get namespace checkout-system || kubectl create namespace checkout-system

# Guard rail (release-readiness-pack R-1/R-2): deployment.yaml requires the checkout-api-secrets
# Secret (DATABASE_URL/REDIS_URL). Fail fast with a clear message instead of letting the
# Deployment apply and pods sit in CreateContainerConfigError.
echo "Checking for required Secret checkout-api-secrets..."
if ! kubectl get secret checkout-api-secrets -n checkout-system >/dev/null 2>&1; then
  echo "ERROR: Secret 'checkout-api-secrets' not found in namespace checkout-system."
  echo "       Create it from k8s/secret.example.yaml with real DATABASE_URL/REDIS_URL values"
  echo "       before deploying. See release-readiness-pack/config-verification.md."
  exit 1
fi

# Apply manifests
echo "Applying Kubernetes manifests..."
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml
kubectl apply -f k8s/pdb.yaml

echo "============================================="
echo "Deployment candidate v2.4 applied."
echo "Verify status using: kubectl get pods -n checkout-system"
echo "============================================="
