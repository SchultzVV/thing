# TODO — Doutorado Moon: Roadmap até submissão

> Última atualização: Abril 2026  
> Objetivo: publicar um paper sobre **quantum-assisted chain-of-thought extraction** com avaliação rigorosa em ground truth supervisionado.

---

## O problema central (pensar junto)

O sistema atual é **não supervisionado por design**: o LLM descobre campos sem saber a resposta correta. Isso é útil na prática, mas **academicamente indefensável** sem ground truth — não podemos calcular F1, recall ou mostrar melhora das iterações.

Precisamos de um **toy model supervisionado** onde:
- O schema seja **conhecido a priori** (campos fixos e tipados)
- As respostas corretas sejam **disponíveis** para comparação
- O conjunto seja **pequeno o suficiente** para o circuito quântico (≤ 8 qubits = 8 campos)
- O problema seja **real e publicável** (não trivial demais)

### Candidatos a toy model

| Dataset | Campos | GT disponível? | Tamanho | Dificuldade OCR | Notas |
|---------|--------|---------------|---------|-----------------|-------|
| **FUNSD** (Form Understanding in Noisy Scanned Documents) | variável por form | ✅ BIO tags | 199 forms | alta (scanned) | [arXiv 1905.13538](https://arxiv.org/abs/1905.13538) — o mais citado |
| **SROIE** (Receipts OCR & IE) | 4 campos fixos: company, date, address, total | ✅ key-value GT | 973 receipts | média | ICDAR 2019 — simples, 4 qubits apenas |
| **CORD** (Consolidated Receipt Dataset) | 30 campos hierárquicos | ✅ | 11K receipts | média | rico mas complexo |
| **Brazilian CPF Declaration** (sintético) | 8 campos fixos | gerar com WeasyPrint | ilimitado | baixa | domínio local, controlado |
| **DocBank** / **PubTables** | estrutura de paper / tabela | ✅ | grande | baixa a média | mais voltado para layout |

**Recomendação**: começar com **SROIE** (4 campos = 4 qubits, GT limpo, benchmark estabelecido) e paralelamente criar um gerador sintético com schema fixo para ter controle total.

---

## Fases do projeto

---

### FASE 0 — Infraestrutura (✅ COMPLETA)

- [x] Pipeline CoT genérico (chain.py, iteration.py, schema_discovery.py)
- [x] Adapters LLM (Ollama + Gemini)
- [x] OCR (PyMuPDF + Tesseract)
- [x] Validação de schema → bit_vector
- [x] Oracle quântico (ClassicalOracle + GroverValidation)
- [x] Backend IBM Quantum
- [x] 33 testes passando
- [x] Docker + Makefile
- [x] Abstract + paper index (18 refs)

---

### FASE 1 — Toy Model Supervisionado 🔲

**Objetivo**: ter um dataset com ground truth para poder calcular métricas e mostrar que o sistema melhora.

#### 1a. Integrar SROIE como dataset primário

- [ ] Baixar SROIE: `wget https://drive.google.com/...` (ou via Kaggle)
- [ ] Criar `moon_cot/datasets/sroie.py`:
  - `load_sroie(path) → List[SROIESample]`
  - `SROIESample(pdf_path, ground_truth: dict{company, date, address, total})`
- [ ] Seed schema fixo para SROIE (4 campos):
  ```json
  [
    {"name": "company",  "field_type": "str",  "required": true},
    {"name": "date",     "field_type": "date", "required": true},
    {"name": "address",  "field_type": "str",  "required": false},
    {"name": "total",    "field_type": "float","required": true}
  ]
  ```
- [ ] Adaptar `MoonCoT` para receber schema fixo (modo `seed`) e reportar EM + F1 por campo

#### 1b. Gerador sintético (controle total)

- [ ] Criar `moon_cot/datasets/synthetic.py`:
  - Gera PDFs via WeasyPrint com campos aleatórios mas schema fixo
  - Parâmetros: n_docs, noise_level (borrão, rotação), campos obrigatórios vs ausentes
  - Retorna `(pdf_bytes, ground_truth_dict)`
- [ ] Isso permite testar o sistema com ruído controlado: 0%, 10%, 30% de campos ausentes ou corrompidos
- [ ] Script: `make generate-synthetic N=100 NOISE=0.1`

#### 1c. Métricas com ground truth

- [ ] Em `moon_cot/benchmark/metrics.py`, adicionar:
  - `exact_match(pred, gt) → float`
  - `field_f1(pred, gt) → dict[field → F1]`
  - `iteration_improvement_curve(snapshots, gt) → List[F1]` ← mostra que cada iter melhora
  - `oracle_precision_recall(bit_vector, gt)` ← valida o oracle contra GT

---

### FASE 2 — Experimentos e Resultados 🔲

**Objetivo**: produzir as tabelas e figuras do paper.

#### 2a. Experimento principal: iteração melhora recall?

- [ ] Rodar SROIE com `max_iter=1,2,3,4,5`, plotar F1 por iteração
- [ ] Hipótese: F1 cresce monotonicamente (Self-Refine confirma isso)
- [ ] Se platô em iter 3 → argumento para early stopping adaptativo

#### 2b. Comparação de backends

- [ ] Ollama llama3.2 vs Ollama llama3.3 vs Gemini 2.5-flash
- [ ] Métricas: F1, LLM calls, latência por doc
- [ ] Tabela: `academic/results/backend_comparison.csv`

#### 2c. Schema mode: seed vs auto vs hybrid

- [ ] Em documentos SROIE (schema conhecido), seed deve ganhar de auto
- [ ] Em documentos "wild" (Moon v1 brasileiro), hybrid deve ganhar
- [ ] Evidência empírica para justificar os 3 modos

#### 2d. Ablation: oracle quântico vs validador clássico

- [ ] Com 4 qubits (SROIE): Grover converge em ⌊π/4·√(16/M)⌋ iters
- [ ] Comparar: (a) validador clássico enumera 2^4=16 estados, (b) Grover faz O(√16)=4 iterações
- [ ] Resultado esperado: equivalentes em exatidão, quadrático em eficiência no simulador
- [ ] Limitação honesta: vantagem real só emerge em n_qubits > 20 (hardware real)

#### 2e. Experimento IBM Quantum (se token disponível)

- [ ] Rodar oracle em `ibm_kyoto` (5 qubits free tier) com SROIE 4-campos
- [ ] Reportar fidelidade vs simulação (`default.qubit`)
- [ ] Erro de decoerência como variável: motivação para circuitos mais curtos

---

### FASE 3 — Formalização Teórica 🔲

**Objetivo**: passar de "demo funcional" para "contribuição científica".

#### 3a. Definir formalmente o Semantic Oracle

- [ ] Definição: $U_f |x\rangle |y\rangle = |x\rangle |y \oplus f(x)\rangle$ onde $f: \{0,1\}^n \to \{0,1\}$ é implementado por um LLM validator
- [ ] Propriedades: $f$ não é um circuito booleano fixo — é uma função aprendida. Em que sentido isso ainda é um oracle válido para Grover?
- [ ] Teorema: *se* o validator tem acurácia $\geq 1-\epsilon$, o Grover modifica para amplificar o estado mais provável com bounded error (citar Regev & Schiff 2008 sobre Grover com oracle ruidoso)

#### 3b. Analogia com aprendizado supervisionado

- [ ] Formalizar: o loop CoT é um **processo de inferência em tempo de teste** (TTT — Test-Time Training), sem atualizações de peso
- [ ] Conexão com Self-Consistency (Wang 2023): múltiplas amostras do LLM ≈ caminhos quânticos; consenso ≈ medição
- [ ] Limitação: o "collapse" quântico é uma metáfora, não uma implementação real de paralelismo quântico

#### 3c. Seção de limitações honestas (exigida por qualquer revisão séria)

- [ ] O oracle semântico não tem a propriedade de superposição real: o LLM roda classicamente
- [ ] A vantagem quântica atual é apenas no processo de *busca* (Grover sobre estados de extração), não na inferência
- [ ] Escalabilidade: n_qubits = n_campos; para 50 campos precisamos de 50 qubits (além do NISQ atual)
- [ ] Caminho real: oracle compacto aprendido, compilado para circuito quântico via síntese automática (Roetteler et al.)

---

### FASE 4 — Escrita do Paper 🔲

**Target**: International Journal of Quantum Information (IJQI) ou workshop em AAAI/EMNLP

#### Estrutura do paper

- [ ] **Abstract** ← já existe em `academic/abstract.md` (revisar após experimentos)
- [ ] **Sec 1 — Introduction**: problema de extração não supervisionada; lacuna de avaliação; proposta
- [ ] **Sec 2 — Background**: CoT, Self-Refine, Reflexion, Grover, NISQ
- [ ] **Sec 3 — Moon Architecture**: 5 camadas, schema discovery, iteration guardrails
- [ ] **Sec 4 — Semantic Oracle**: definição formal, propriedades, limitações
- [ ] **Sec 5 — Experiments**: SROIE (principal) + sintético (ablation) + Moon v1 (aplicação real)
- [ ] **Sec 6 — Results**: tabelas + curvas de convergência + Grover vs clássico
- [ ] **Sec 7 — Discussion**: quando usar; escalabilidade; trabalho futuro
- [ ] **Sec 8 — Conclusion**
- [ ] **Apêndice A**: circuito PennyLane completo
- [ ] **Apêndice B**: prompts CoT utilizados

#### Tarefas de escrita

- [ ] Criar `academic/paper.tex` (template LNCS ou IEEE)
- [ ] Criar `academic/figures/` (curvas F1, diagrama arquitetura, circuito Grover)
- [ ] Submeter preprint em arXiv antes da submissão formal

---

### FASE 5 — Extensões Futuras (pós-paper) 🔲

- [ ] **Compilação automática do oracle**: dado o `bit_vector` schema, gerar circuito quântico equivalente via síntese (sem LLM em runtime quântico)
- [ ] **Quantum embedding**: usar tensor networks (Stoudenmire 2016) para representar o espaço de extrações possíveis
- [ ] **Multi-document**: superposição de N documentos similares; Grover busca o que mais satisfaz o schema
- [ ] **FUNSD**: avaliação em dataset canônico de form understanding com campos variáveis
- [ ] **Integração Moon v1**: substituir o pipeline atual do dataprep ambiental pelo Moon v2

---

## Decisão imediata — qual toy model começar?

```
Opção A: SROIE (recomendado para paper rápido)
  + GT limpo, 4 campos = 4 qubits (circuito pequeno)
  + Benchmark já estabelecido (comparação com SotA possível)
  - Não é em português, contexto diferente do Moon v1

Opção B: Gerador sintético em português
  + Controle total do ruído e schema
  + Contextualmente alinhado com o caso de uso real (licenciamento)
  - Sem comparação com SotA externo
  - Precisa ser construído do zero

Opção C: Ambos (mais trabalho, mais forte academicamente)
  Sintético para ablation (Fase 1b)
  SROIE para resultado principal (Fase 1a)
```

**Sugestão**: começar pelo gerador sintético (Fase 1b) porque dá controle total para testar o oracle quântico com schema exatamente de n=4 campos, e depois usar SROIE para o resultado externo.

---

## Arquivos a criar (próxima sessão)

```
moon_cot/datasets/
  __init__.py
  sroie.py          # loader do dataset SROIE
  synthetic.py      # gerador de PDFs com GT
  base.py           # ExtractionSample dataclass

academic/
  paper.tex         # draft do paper
  figures/          # diagramas e plots

tests/
  test_datasets.py  # testes do loader + gerador
  test_eval.py      # testes das métricas com GT
```
