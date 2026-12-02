pipeline {
    agent any
    options {
        disableConcurrentBuilds()
        timeout(time: 120, unit: 'MINUTES')
    }
    parameters {
        booleanParam(name: 'RUN_AZURE_EXPERIMENT', defaultValue: false, description: 'Submit separate Azure ML training')
        booleanParam(name: 'PUSH_IMAGE', defaultValue: false, description: 'Publish the verified image to ACR')
        string(name: 'DVC_REMOTE_URL', defaultValue: '', description: 'Optional Azure DVC remote URL')
        string(name: 'ACR_SERVER', defaultValue: 'placementacr.azurecr.io')
        string(name: 'AZURE_RESOURCE_GROUP', defaultValue: 'rg-mlops-exp')
        string(name: 'AZURE_WORKSPACE', defaultValue: 'mlops-workspace')
        string(name: 'AZURE_COMPUTE', defaultValue: 'placement-cluster')
    }
    environment {
        PYTHON = '.venv\\Scripts\\python.exe'
        DVC = '.venv\\Scripts\\dvc.exe'
    }
    stages {
        stage('Install and test') {
            steps {
                script { if (isUnix()) { error('This pipeline requires a Windows agent with Docker and Python 3.11') } }
                bat 'py -3.11 -m venv .venv'
                bat '%PYTHON% -m pip install -r requirements.txt httpx2==2.14.0'
                bat '%PYTHON% -m unittest discover -s tests -v'
            }
        }
        stage('Pull data and train') {
            steps {
                withCredentials([string(credentialsId: 'AZURE_STORAGE_CONNECTION_STRING', variable: 'AZURE_STORAGE_CONNECTION_STRING')]) {
                    powershell '''
                        if ($env:DVC_REMOTE_URL) {
                            & $env:DVC remote modify --local azureblob url $env:DVC_REMOTE_URL
                            if ($LASTEXITCODE -ne 0) { throw "DVC remote setup failed" }
                        }
                        & $env:DVC pull data/placementdata.csv.dvc
                        if ($LASTEXITCODE -ne 0) { throw "DVC pull failed" }
                    '''
                }
                bat 'set "PATH=%CD%\\.venv\\Scripts;%PATH%" && dvc repro'
                archiveArtifacts artifacts: 'models/model.pkl,models/metadata.json,dvc.lock', fingerprint: true
                bat '%PYTHON% scripts/verify_deployment.py'
            }
        }
        stage('Build and test the image') {
            steps {
                powershell '''
                    $image = "placement-api:$env:GIT_COMMIT"
                    docker build -t $image .
                    if ($LASTEXITCODE -ne 0) { throw "Docker build failed" }
                    $container = docker run --rm -d -p 127.0.0.1::8000 $image
                    if ($LASTEXITCODE -ne 0) { throw "Docker run failed" }
                    try {
                        $location = docker port $container 8000/tcp
                        if ($LASTEXITCODE -ne 0) { throw "Container port lookup failed" }
                        & $env:PYTHON scripts/verify_deployment.py --url "http://$location" --timeout 60
                        if ($LASTEXITCODE -ne 0) { throw "Container verification failed" }
                    } finally {
                        docker rm -f $container | Out-Null
                    }
                '''
            }
        }
        stage('Push to Azure Container Registry') {
            when { expression { params.PUSH_IMAGE } }
            steps {
                withCredentials([
                    string(credentialsId: 'AZURE_CLIENT_ID', variable: 'AZURE_CLIENT_ID'),
                    string(credentialsId: 'AZURE_CLIENT_SECRET', variable: 'AZURE_CLIENT_SECRET'),
                ]) {
                    powershell '''
                        $env:AZURE_CLIENT_SECRET | docker login $env:ACR_SERVER --username $env:AZURE_CLIENT_ID --password-stdin
                        if ($LASTEXITCODE -ne 0) { throw "Registry login failed" }
                        try {
                            $image = "$env:ACR_SERVER/placement-api:$env:GIT_COMMIT"
                            docker tag "placement-api:$env:GIT_COMMIT" $image
                            if ($LASTEXITCODE -ne 0) { throw "Tagging failed" }
                            docker push $image
                            if ($LASTEXITCODE -ne 0) { throw "Registry push failed" }
                        } finally {
                            docker logout $env:ACR_SERVER | Out-Null
                        }
                    '''
                }
            }
        }
        stage('Azure ML experiment') {
            when { expression { params.RUN_AZURE_EXPERIMENT } }
            steps {
                withCredentials([
                    string(credentialsId: 'AZURE_CLIENT_ID', variable: 'AZURE_CLIENT_ID'),
                    string(credentialsId: 'AZURE_CLIENT_SECRET', variable: 'AZURE_CLIENT_SECRET'),
                    string(credentialsId: 'AZURE_TENANT_ID', variable: 'AZURE_TENANT_ID'),
                    string(credentialsId: 'AZURE_SUBSCRIPTION_ID', variable: 'AZURE_SUBSCRIPTION_ID'),
                ]) {
                    bat '%PYTHON% azure_ml_job.py --compute "%AZURE_COMPUTE%"'
                }
            }
        }
    }
}
