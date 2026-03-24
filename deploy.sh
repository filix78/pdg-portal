#!/bin/bash
# Deploy the application to the server

docker volume create pdg-portal-db
docker build -t pdg-portal:latest .
docker run -d -p 5100:8080 --env-file .env -v pdg-portal-db:/app/db --name pdg-portal  pdg-portal:latest