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
http://localhost:5000 (Atual: 7894)
```

---

## 🚀 Como usar

1. **Informe o caminho da pasta** que deseja escanear (ex: `/home/usuario/Downloads` ou `C:\Users\usuario\Documentos`)
2. Clique em **Escanear**
3. Navegue pelas abas:
   - **Idênticos** — arquivos com conteúdo 100% igual (mesmo hash MD5)
   - **Similares** — arquivos com nomes parecidos (≥80% de similaridade)
4. **Selecione** os arquivos que deseja remover (checkboxes)
5. Escolha uma ação:
   - 📄 **Salvar Relatório** — gera um `.json` e um `.csv` em `/reports/`
   - 📦 **Mover para Quarentena** — move para `/quarantine/` (pode recuperar depois)
   - 🗑️ **Deletar** — remove permanentemente

---

## 📁 Estrutura de pastas gerada

```
duplicate_finder/
├── app.py              ← aplicação principal
├── requirements.txt
├── templates/
│   └── index.html      ← interface web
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
REPORTS_DIR = Path("reports")
QUARANTINE_DIR = Path("quarantine")
```

---

## ⚠️ Avisos

- A ação de **deletar é irreversível** — prefira quarentena em caso de dúvida
- Arquivos em quarentena ficam em `/quarantine/` e podem ser deletados manualmente depois
- O scanner ignora arquivos sem permissão de leitura e lista os erros nas estatísticas
