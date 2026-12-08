# Material suplementar — Manutenibilidade Sintética

Material suplementar do artigo **"Manutenibilidade Sintética: uma avaliação comparativa de complexidade ciclomática e code smells entre desenvolvedores e modelos de linguagem"** (Ana Oliveira, Erick Martins e Melissa Rego — Universidade de Pernambuco).

O estudo compara, em nove métodos Java de projetos de código aberto, a implementação original do desenvolvedor com as gerações do Gemini 3.1 Pro e do Claude Opus 5.5, quanto à validade funcional (compilação e testes do projeto), à complexidade ciclomática do método (Lizard) e aos code smells (SonarQube Community Build 26.11.0.134175, perfil Sonar way comprehensive). O protocolo segue Corso et al. (ICPC 2024, https://doi.org/10.1145/3643916.3644402).

## Conteúdo

| Pasta / arquivo | Conteúdo |
| --- | --- |
| `config.json` | Janela de commits (01/07/2026 a 31/10/2026), critérios de seleção, versão e imagem do SonarQube, instrução do prompt |
| `dados/01_repos.json` | Repositórios Java retornados pela busca no GitHub (≥ 500 estrelas, push na janela), com a marcação de projetos Maven |
| `dados/02_candidatos.jsonl` | Métodos candidatos extraídos dos commits da janela |
| `dados/02_processados.jsonl` | Repositórios processados na extração |
| `dados/03_classificados.jsonl` | Candidatos com categoria de dependência (autocontido, classe, externo), evidências e complexidade |
| `estudo/tarefas.csv` | As nove tarefas: repositório, commit, arquivo, linhas, assinatura, categoria e classe de teste |
| `estudo/humano/` | Classe original de cada tarefa, no commit selecionado |
| `estudo/prompts/` | Prompt enviado aos modelos em cada tarefa (classe sem o corpo do método + instrução) |
| `estudo/respostas/` | Respostas brutas dos dois modelos, como recebidas nas interfaces de chat |
| `estudo/registro_geracoes.csv` | Registro das gerações (modelo exibido na interface, conversa nova) |
| `estudo/resultados/resultados_por_versao.csv` e `.json` | Resultados por versão: situação (inválida, incorreta, plausível), cobertura, CC, LOC e code smells |
| `estudo/resultados/estatisticas.md` | Testes de Friedman e Wilcoxon (com Holm) e correlação bisserial por postos |
| `estudo/resultados/build_*.json`, `cobertura_*.json`, `t07_suite_modulo.json` | Saídas brutas de compilação, testes, cobertura (JaCoCo) e análise do SonarQube |
| `estudo/resultados/perfis_sonarqube.json` | Comparação dos perfis Sonar way core e Sonar way comprehensive |
| `scripts/` | Código de seleção, geração dos prompts, execução e análise |

## Scripts, na ordem de execução

1. `01_buscar_repos.py` — busca os repositórios no GitHub e filtra projetos Maven (use `GITHUB_TOKEN` para limites maiores).
2. `02_extrair_metodos.py` — clona o histórico da janela e extrai métodos novos com JavaDoc, ≥ 5 linhas, em `src/main` e com classe de teste; calcula a complexidade ciclomática de cada método com o Lizard.
3. `03_classificar.py` — classifica a dependência contextual de cada candidato (`dependencias.py`).
4. `04_selecionar_tarefas.py` — seleciona as tarefas por estrato e gera os prompts.
5. `05_compilar_testar_sonar.py` — para cada versão (humano, Claude, Gemini): insere o método no projeto, compila e testa em contêiner Docker (`maven_docker.py`), classifica a geração e analisa no SonarQube com bytecode e classpath; inclui as versões de controle com code smells conhecidos.
6. `06_descartar_tarefas.py` — quando o método original não atende aos critérios (compilação, testes ou cobertura ≥ 80%), descarta-o e seleciona o próximo candidato do mesmo estrato.
7. `07_cobertura_original.py` — mede a cobertura da implementação original nos projetos em que o JaCoCo não gravou dados na etapa 5.
8. `08_cobertura_suite.py` — mede a cobertura da implementação original pela suíte de testes do módulo (JaCoCo), como em Corso et al.
9. `09_analisar_resultados.py` — consolida os resultados, filtra os code smells pelo intervalo do método e calcula as estatísticas.

A inspeção manual de equivalência semântica das gerações plausíveis foi feita pelos autores e está descrita no artigo.

## Ambiente

- Python 3.13 com as dependências de `requirements.txt` (`pip install -r requirements.txt`).
- Docker, com as imagens oficiais do Maven (JDK 8, 11, 17 e 21, conforme o projeto).
- SonarQube Community Build 26.11.0.134175 em contêiner (imagem fixada por digest em `config.json`), com o perfil Sonar way comprehensive ativo para Java.
- Credenciais locais do SonarQube em `.sonar_local.json` (não versionado; copie `.sonar_local.json.exemplo` e preencha).

Os projetos analisados não estão incluídos: são clonados pelos scripts a partir dos repositórios e commits listados em `estudo/tarefas.csv`.
