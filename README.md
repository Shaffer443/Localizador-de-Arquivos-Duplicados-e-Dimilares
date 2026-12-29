# 🔍 DupeFinder — Localizador de Arquivos Duplicados

Aplicação web local (Flask) para encontrar e gerenciar arquivos duplicados e similares em qualquer pasta do seu sistema.

---

## 📦 Instalação

### 1. Instalar dependências
```bash
pip install -r requirements.txt
```

### 2. Rodar o servidor
```bash
python app.py
```

### 3. Abrir no navegador
```
http://localhost:7894
```

---

## 🚀 Como usar

1. **Informe o caminho da pasta** que deseja escanear (ex: `/home/usuario/Downloads` ou `C:\Users\usuario\Documentos`)
2. Clique em **Escanear**
3. Navegue pelas abas:
   - **Idênticos** — arquivos com conteúdo 100% igual (mesmo hash MD5)
   - **Similares** — arquivos com nomes parecidos (≥80% de similaridade)
4. Na aba Idênticos, use **Marcar duplicatas**: marca todas as cópias menos uma por grupo. Escolha manter a mais antiga, a mais recente ou o caminho mais curto. Cópias em lixeira só são mantidas se não houver outra
5. Escolha uma ação:
   - 📄 **Salvar Relatório**: gera `.json` e `.csv` em `reports/`
   - 📦 **Mover para Quarentena**: move para a pasta escolhida
   - 🗑️ **Deletar**: remove permanentemente

### 🔒 Trava de segurança
O servidor bloqueia a ação inteira se ela apagaria todas as cópias de um conteúdo, se algum arquivo mudou desde o scan ou se não fez parte do último scan. Atalhos (symlinks) são ignorados. A trava não protege arquivos únicos da aba Similares.

### 📦 Quarentena recuperável
- Informe o caminho completo (ex.: `/media/usuario/PENDRIVE/quarentena` ou `E:\quarentena`). Vazio usa `quarantine/` ao lado do `app.py`. A pasta-mãe precisa existir.
- Cada lote preserva a estrutura de pastas; o `dupefinder_manifest.csv` guarda origem, destino e hash. Não apague esse arquivo.
- A cópia é conferida por hash antes de apagar o original.
- **Restaurar quarentena** devolve todos os arquivos da pasta informada, sem sobrescrever nada.
- Pendrives FAT32 não aceitam arquivos de 4 GB ou mais.
- Arquivos movidos pela versão anterior não têm manifesto e precisam ser restaurados manualmente.

---

## 📁 Estrutura de pastas gerada

```
duplicate_finder/
├── app.py              ← aplicação principal
├── requirements.txt
├── index.html          ← interface web
├── reports/            ← relatórios salvos (JSON + CSV)
│   └── report_YYYYMMDD_HHMMSS.json/.csv
└── quarantine/         ← arquivos movidos para quarentena
```

---

## 🔬 Como funciona a detecção

| Tipo | Método | Critério |
|------|--------|----------|
| **Idênticos** | Hash MD5 do conteúdo | 100% igual, nome pode ser diferente |
| **Similares** | SequenceMatcher (nome sem extensão) | ≥ 80% de similaridade de nome, mesma extensão |

> **Por que MD5 e não apenas nome?**  
> Arquivos podem ter nomes diferentes e conteúdo igual (ex: `foto.jpg` copiado como `imagem_backup.jpg`).  
> O hash garante que o conteúdo seja **realmente** idêntico, independente do nome.

---

## ⚙️ Configurações (em `app.py`)

```python
SIMILARITY_THRESHOLD = 0.80   # % mínimo de similaridade de nome (0.0 a 1.0)
MIN_FILE_SIZE = 1              # tamanho mínimo em bytes (ignora arquivos vazios)
REPORTS_DIR = BASE_DIR / "reports"
QUARANTINE_DIR = BASE_DIR / "quarantine"
```

---

## ⚠️ Avisos

- A ação de **deletar é irreversível** — prefira quarentena em caso de dúvida
- A quarentena na mesma unidade não libera espaço até você apagá-la
- O scanner ignora arquivos sem permissão de leitura e lista os erros nas estatísticas
