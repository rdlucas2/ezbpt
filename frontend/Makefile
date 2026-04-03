.PHONY: dev build preview docker-build docker-run clean

PORT?=5173

dev:
	npm --prefix frontend install
	npm --prefix frontend run dev

build:
	npm --prefix frontend install
	npm --prefix frontend run build

preview:
	npm --prefix frontend run preview -- --port $(PORT)

docker-build:
	docker build -t boilerplate-ui:latest -f frontend/Dockerfile .

docker-run:
	docker run --rm -it -p 8080:80 boilerplate-ui:latest

clean:
	rm -rf frontend/node_modules frontend/dist