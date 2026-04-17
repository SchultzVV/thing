# Moon v2 — Makefile
# Uso: make <alvo> [PDF=caminho] [BACKEND=ollama|gemini] [MODEL=llama3.2] [SCHEMA=seed.json]
#
# Exemplos rápidos:
#   make build
#   make test
#   make run PDF=/data/doc.pdf
#   make run PDF=/data/doc.pdf BACKEND=gemini QUANTUM=1
#   make benchmark V1_OUTPUT=../Moon/dataprep/output/ PDFS=../Moon/dataprep/inbox/
#   make shell

IMAGE   ?= moon-cot
DATAPREP ?= /home/v/Desktop/Moon/dataprep
PDF     ?=
BACKEND ?= ollama
MODEL   ?=
SCHEMA  ?=
OUTPUT  ?=
V1_OUTPUT ?=
PDFS    ?=
QUANTUM ?=

# Flags opcionais passadas para run.py
_BACKEND_FLAG  = $(if $(BACKEND),--backend $(BACKEND),)
_MODEL_FLAG    = $(if $(MODEL),--model $(MODEL),)
_SCHEMA_FLAG   = $(if $(SCHEMA),--seed-schema $(SCHEMA),)
_OUTPUT_FLAG   = $(if $(OUTPUT),--out $(OUTPUT),)
_QUANTUM_FLAG  = $(if $(QUANTUM),--quantum,)

# Volume com dataprep (somente-leitura) + pasta de dados atual
DOCKER_RUN = docker run --rm \
	-v $(DATAPREP):/dataprep:ro \
	-v $(CURDIR)/data:/data \
	-e MOON_DATAPREP_PATH=/dataprep \
	$(IMAGE)

.PHONY: help build rebuild test shell run benchmark clean prune logs

## Mostra este menu
help:
	@echo ""
	@echo "  Moon v2 — comandos disponíveis"
	@echo "  ────────────────────────────────────────────────────"
	@echo "  make build               Constrói a imagem Docker"
	@echo "  make rebuild             Reconstrói sem cache"
	@echo "  make test                Roda 33 testes dentro do container"
	@echo "  make shell               Abre bash interativo no container"
	@echo ""
	@echo "  make run PDF=<caminho>   Extrai um PDF (path dentro de /data ou absoluto)"
	@echo "    Opções:"
	@echo "    BACKEND=ollama|gemini  (padrão: ollama)"
	@echo "    MODEL=llama3.2         sobrescreve o modelo Ollama"
	@echo "    SCHEMA=seed.json       schema semente (modo hybrid)"
	@echo "    OUTPUT=result.json     salva JSON na pasta ./data/"
	@echo "    QUANTUM=1              ativa validação com Grover"
	@echo ""
	@echo "  make benchmark           Compara v1 vs v2"
	@echo "    V1_OUTPUT=<path>       pasta com JSONs do Moon v1"
	@echo "    PDFS=<path>            pasta com PDFs originais"
	@echo ""
	@echo "  make clean               Remove imagem local"
	@echo "  make prune               Remove containers/imagens parados"
	@echo "  ────────────────────────────────────────────────────"
	@echo ""

## Constrói a imagem (usa cache quando possível)
build:
	docker build -t $(IMAGE) .

## Reconstrói do zero (ignora cache — útil após mudar requirements.txt)
rebuild:
	docker build --no-cache -t $(IMAGE) .

## Roda a suite completa de testes
test:
	$(DOCKER_RUN) python -m pytest tests/ -v --tb=short

## Abre bash interativo dentro do container
shell:
	docker run --rm -it \
		-v $(DATAPREP):/dataprep:ro \
		-v $(CURDIR)/data:/data \
		-e MOON_DATAPREP_PATH=/dataprep \
		$(IMAGE) bash

## Extrai um PDF (obrigatório: PDF=<caminho>)
run:
ifndef PDF
	$(error Defina o PDF a processar: make run PDF=/data/meu_doc.pdf)
endif
	@mkdir -p $(CURDIR)/data
	$(DOCKER_RUN) python run.py \
		--pdf $(PDF) \
		$(_BACKEND_FLAG) \
		$(_MODEL_FLAG) \
		$(_SCHEMA_FLAG) \
		$(_OUTPUT_FLAG) \
		$(_QUANTUM_FLAG)

## Benchmark Moon v1 vs v2
benchmark:
ifndef V1_OUTPUT
	$(error Defina V1_OUTPUT: make benchmark V1_OUTPUT=../Moon/dataprep/output/ PDFS=../Moon/dataprep/inbox/)
endif
	$(DOCKER_RUN) python run.py \
		--benchmark \
		--v1-output $(V1_OUTPUT) \
		--pdfs $(PDFS) \
		$(_BACKEND_FLAG)

## Remove a imagem local
clean:
	docker rmi $(IMAGE) 2>/dev/null || true

## Remove containers parados + imagens dangling
prune:
	docker container prune -f
	docker image prune -f
