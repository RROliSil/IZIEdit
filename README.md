<div align="center">

<img src="assets/icon.png" width="96" alt="IZIEdit Logo" />

# 🎨 IZIEdit — Editor Visual Multi-Módulo para RH & Endomarketing

**Suíte desktop offline e modular criada para facilitar muito o dia a dia dos colaboradores**, eliminando horas de edição manual em softwares gráficos (Affinity / Photoshop) e permitindo gerar **Bonecos de Natal frente e verso 300 DPI** e **Cartões Comemorativos de Aniversário em alta resolução** em poucos segundos.

![Python](https://img.shields.io/badge/Python_3.10+-3776AB?style=flat-square&logo=python&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/CustomTkinter-1F6AA5?style=flat-square)
![Pillow + NumPy](https://img.shields.io/badge/Pillow_%2B_NumPy-Imaging-0EA5E9?style=flat-square)
![ReportLab](https://img.shields.io/badge/ReportLab-PDF_300_DPI-EF4444?style=flat-square)
![PyInstaller + Inno Setup](https://img.shields.io/badge/PyInstaller_%2B_Inno_Setup-Offline-10B981?style=flat-square)

</div>

---

## 💡 Por que o IZIEdit facilita tanto o dia a dia?

Em ações de RH, endomarketing e confraternizações, montar cartões personalizados de aniversário ou dezenas de bonecos frente e verso manualmente em editores gráficos consome horas e gera erros frequentes de alinhamento ou enquadramento.

Com o **IZIEdit**, **qualquer colaborador — sem conhecimento técnico ou de design** — escolhe o módulo na Tela Home, arrasta a foto, ajusta posição/zoom/rotação em tempo real e exporta em **PNG, PDF 300 DPI** ou copia direto para o **WhatsApp / Teams (`Ctrl+V`)** com 1 clique.

---

## ✨ Principais Funcionalidades

### 🏠 Tela Home & Arquitetura Multi-Módulo (`CustomTkinter + TkinterDnD2`)
- **Navegação Unificada:** tela inicial com miniaturas clicáveis de cada módulo sincronizadas com um seletor dropdown na barra superior, adaptando automaticamente os controles ao módulo ativo.

### 🎄 Módulo Bonecos de Natal (Duplex 300 DPI)
- **Grade 2x2 com Drag & Drop:** 4 slots independentes com arrastar e soltar imagens (`.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.tiff`) ou seleção por clique.
- **12 Opções de Templates Combináveis:** 4 personagens base (**Papai Noel**, **Duende**, **Grinch** e **Árvore de Natal**), incluindo versões com mensagens festivas (**"Boas festas !"** e **"Feliz Natal !"**) cujo texto permanece legível mesmo no verso espelhado.
- **Editor Interativo Duplo (`Foto` e `Molde`):** arraste livre, zoom, rotação (`-30°` a `+30°`), espelhamento horizontal, correção automática de orientação **EXIF** e edição ao vivo da máscara oval do rosto.
- **Exportação PDF Vetorial 300 DPI (ReportLab):** layouts **A4 — 4 por folha (Frente & Verso)** com colunas trocadas automaticamente na Página 2 e **A4 — 1 por folha (8 páginas)**, além de guias vetoriais pontilhadas de corte (`~3 mm`).

### 🎂 Módulo Aniversário (Cartões Comemorativos 300 DPI)
- **Preview 9:16 em Tempo Real (`< 1 ms/quadro`):** motor otimizado com cache de camadas e fontes (`lru_cache`), refinamento nítido (`LANCZOS`) ao soltar o mouse/slider e Drag & Drop de foto.
- **Moldura Dourada & Edição ao Vivo:** moldura quadrada com cantos arredondados (anti-aliasing 2x), sombra projetada suave, campo **Nome** com auto-redimensionamento de fonte para nomes longos e campo **Data** com máscara automática flexível (`DD/MM/AA` a `DD/MM/AAAA`).
- **Copiar com 1 Clique & Exportação 300 DPI:** botão **Copiar Imagem** (`CF_DIB` nativo do Windows para colar com `Ctrl+V` no WhatsApp, Teams ou e-mail) e exportação em **PNG** e **PDF 300 DPI (`1536×2752 px`)** sem margens brancas.

### 📦 100% Offline, Portátil & Instalador Windows
- Empacotável em executável único (`.exe` via **PyInstaller**) e instalador Windows via **Inno Setup 6** (instalação sem exigir permissão de administrador).

---

## 🗂️ Estrutura do Projeto

```text
IZIEdit/
├── main.py                            # Interface desktop multi-módulo (Home, Bonecos de Natal e Aniversário)
├── templates_config.py                # Definição dos 4 templates base + 8 variantes com texto e máscaras ovais
├── image_composer.py                  # Motor Pillow do módulo Bonecos de Natal (EXIF, máscara oval, verso espelhado)
├── birthday_composer.py               # Motor Pillow + NumPy do módulo Aniversário (cache <1ms e 1536x2752 px)
├── pdf_exporter.py                    # Exportador ReportLab/Pillow 300 DPI (PDF duplex, PNG e PDF full-bleed)
├── templates/                         # Artes PNG RGBA dos módulos (bonecos + fundo comemorativo genérico)
│   ├── papai_noel.png
│   ├── duende.png
│   ├── grinch.png
│   ├── arvore.png
│   └── aniversario_bg.png
├── assets/
│   ├── icon.png                       # Ícone oficial IZIEdit (PNG)
│   └── iziedit.ico                    # Ícone multi-resolução para janela e executável Windows
├── requirements.txt                   # Dependências Python
└── ESTRUTURA_E_REGRAS_DE_NEGOCIO.txt  # Documentação técnica e regras de negócio completas
```

---

## 🚀 Como Executar

```bash
# 1. Instalar dependências
pip install -r requirements.txt

# 2. Executar o aplicativo
python main.py
```

### Gerar Executável Único (Windows `.exe`)

```bash
pyinstaller --onefile --windowed --name IZIEdit --icon "assets/iziedit.ico" --add-data "templates;templates" --add-data "assets;assets" main.py
```

---

## 📄 Documentação Técnica

Consulte [`ESTRUTURA_E_REGRAS_DE_NEGOCIO.txt`](ESTRUTURA_E_REGRAS_DE_NEGOCIO.txt) para detalhes completos de arquitetura, coordenadas das máscaras, cache de renderização e regras de negócio.
