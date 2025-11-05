pipeline {
    agent any
    stages {
        stage('Pull Code') {
            steps { git 'https://github.com/bhavyasri1623/renthub.git' }
        }
        stage('Test Build') {
            steps { sh 'docker build -t renthub .' }
        }
        stage('Deploy Container') {
            steps {
                sh 'docker stop renthub || true'
                sh 'docker rm renthub || true'
                sh 'docker run -d --name renthub -p 5000:5000 renthub'
            }
        }
    }
}
