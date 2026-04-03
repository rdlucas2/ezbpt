# ezbpt - Easy Boilerplate Templating


This repository uses a python backend to generate boilerplate projects for developers via copier. The vue frontend provides a simple UI to select the template and answer copier questions and output the generated code for the end user. 

## watch the logs:
`docker compose up --build`

## remove containers
`docker compose down`

## an easy way to build/run the containers and kill them when done
`docker compose up --build --no-cache -d; read -p "press any key to stop the container" -n 1 -s -r; docker compose down`

# Ensure frontend/.env has: VITE_API_URL=http://localhost:8000

# UI -> http://localhost:8080
# API -> http://localhost:8000
