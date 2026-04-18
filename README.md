# Moon v2 — Generic Chain-of-Thought PDF → JSON Extractor

> **Research prototype** | Doctoral project | April 2026  
> Extends [Moon v1](../Moon/dataprep) (Brazilian environmental licensing) into a domain-agnostic extraction framework with a quantum oracle extension.

---

## O que é

**Moon v2** transforma PDFs não estruturados em JSON validado usando um loop de raciocínio em cadeia (Chain-of-Thought). O sistema:

1. Extrai texto via PyMuPDF + OCR (Tesseract PT)
2. Infere um schema de campos com um LLM (Ollama local ou Gemini)
3. Pré-preenche campos de alta confiança com regex determinísticos
4. Refina em até 5 iterações via Self-Refine / Reflexion
5. Valida o JSON contra o schema → produz um `bit_vector` de aceitação
6. *(Opcional)* Executa o oracle de Grover (PennyLane) para amplificar o estado de extração válido

---

## Arquitetura

```
PDF
 └─ OCR (PyMuPDF + Tesseract)
     └─ Schema Discovery (LLM auto/seed/hybrid)
         └─ Regex Pre-fill
             └─ Iterative CoT Loop (max 5 iters)
                 └─ Schema Validator → bit_vector
                     └─ Quantum Oracle (Grover) ← opcional
                         └─ JSON estruturado
```

### Módulos

| Módulo | Descrição |
|--------|-----------|
| `moon_cot/llm/` | Adapters para Ollama e Gemini; factory pattern |
| `moon_cot/extractors/` | OCR (PyMuPDF+Tesseract) + regex domain-agnósticos |
| `moon_cot/core/` | SchemaDiscovery, IterationEngine, MoonCoT chain |
| `moon_cot/validators/` | Validação de schema → bit_vector |
| `moon_cot/quantum/` | ClassicalOracle, GroverValidation, IBMRunner |
| `moon_cot/benchmark/` | Métricas + runner (v1 vs v2) |

---

## Quickstart (Docker — sem instalar nada localmente)

### 1. Build

```bash
make build
```

### 2. Testes

```bash
make test
# 33 passed in ~2s
```

### 3. Extrair um PDF

```bash
# Coloque o PDF em ./data/
cp meu_doc.pdf data/

make run PDF=/data/meu_doc.pdf
# Saída: ./data/meu_doc_moon.json
```

### 4. Opções avançadas

```bash
# Gemini como backend
make run PDF=/data/doc.pdf BACKEND=gemini

# Mudar modelo Ollama
make run PDF=/data/doc.pdf MODEL=llama3.3

# Schema semente (modo hybrid)
make run PDF=/data/doc.pdf SCHEMA=/data/seed.json

# Com validação Grover
make run PDF=/data/doc.pdf QUANTUM=1

# Benchmark Moon v1 vs v2
make benchmark \
  V1_OUTPUT=../Moon/dataprep/output/ \
  PDFS=../Moon/dataprep/inbox/
```

### 5. Shell interativo

```bash
make shell
# bash dentro do container com todos os deps instalados
```

---

## Todos os comandos `make`

```
make help        # menu completo
make build       # build com cache
make rebuild     # build sem cache (após mudar requirements.txt)
make test        # 33 testes
make shell       # bash interativo
make run         # extração de PDF (PDF= obrigatório)
make benchmark   # comparação v1 vs v2
make clean       # remove imagem local
make prune       # remove containers/imagens parados
```

---

## Configuração (`config.yaml`)

```yaml
llm:
  backend: ollama               # ollama | gemini
  ollama_model: llama3.2
  ollama_base_url: http://localhost:11434
  gemini_model: gemini-2.5-flash

pipeline:
  max_iterations: 5
  ocr_threshold: 150            # DPI mínimo para acionar OCR
  schema_mode: auto             # auto | seed | hybrid

quantum:
  default_device: default.qubit # default.qubit | ibm_kyoto
  n_grover_iterations: auto
```

Para usar IBM Quantum real, defina `IBM_QUANTUM_TOKEN` no ambiente:

```bash
docker run --rm -e IBM_QUANTUM_TOKEN=<token> \
  -v ./data:/data moon-cot \
  python run.py --pdf /data/doc.pdf --quantum
```

---

## Estrutura do projeto

```
.
├── Dockerfile
├── docker-compose.yml
├── Makefile
├── requirements.txt
├── config.yaml
├── run.py                      # CLI principal
├── moon_cot/
│   ├── llm/                    # base.py, ollama_adapter.py, gemini_adapter.py, factory.py
│   ├── extractors/             # ocr.py, regex.py
│   ├── core/                   # schema_discovery.py, iteration.py, chain.py
│   ├── validators/             # schema_val.py
│   ├── quantum/                # oracle.py, grover.py, ibm_runner.py
│   └── benchmark/              # metrics.py, runner.py
├── tests/                      # 33 testes (pytest)
├── notebooks/
│   └── quantum_oracle.ipynb    # demo step-by-step
├── academic/
│   ├── abstract.md             # abstract do paper
│   └── paper_index.md          # 18 referências indexadas
└── data/                       # PDFs de entrada / JSONs de saída (gitignored)
```

---

## Stack

| Componente | Tecnologia |
|-----------|-----------|
| Runtime | Python 3.11-slim (Docker) |
| OCR | PyMuPDF 1.27 + Tesseract 5 (PT) |
| LLM local | Ollama (qualquer modelo GGUF) |
| LLM cloud | Google Gemini 2.5 Flash |
| Quantum | PennyLane 0.44 + Qiskit 2.2.2 |
| IBM Quantum | qiskit-ibm-runtime + pennylane-qiskit |
| Testes | pytest 9.0 |

---

## Referências principais

- Wei et al. 2022 — [Chain-of-Thought Prompting](https://arxiv.org/abs/2201.11903)
- Madaan et al. 2023 — [Self-Refine](https://arxiv.org/abs/2303.17651)
- Shinn et al. 2023 — [Reflexion](https://arxiv.org/abs/2303.11366)
- Grover 1996 — [Fast Quantum Search](https://dl.acm.org/doi/10.1145/237814.237866)
- Chen et al. 2025 — [CoT + Grover](https://arxiv.org/abs/2505.04880)

Ver [academic/paper_index.md](academic/paper_index.md) para a lista completa (18 papers).

---

## Status

| Componente | Estado |
|-----------|--------|
| Pipeline CoT completo | ✅ |
| Adapter Ollama + Gemini | ✅ |
| Quantum oracle (simulação) | ✅ |
| IBM Quantum backend | ✅ (requer token) |
| 33/33 testes passando | ✅ |
| Docker + Makefile | ✅ |
| **Toy model supervisionado** | 🔲 próxima fase |
| **Avaliação com ground truth** | 🔲 próxima fase |
| **Paper submetido** | 🔲 |
