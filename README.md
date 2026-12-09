<div align="center">

<img src="assets/icon.png" width="96" alt="NatalBonecos Logo" />

# 🎄 NatalBonecos — Montador Frente e Verso de Bonecos de Natal

**Ferramenta desktop criada para facilitar o dia a dia dos colaboradores**, eliminando horas de edição manual em softwares gráficos (Affinity / Photoshop) e gerando bonecos natalinos frente e verso em **PDF 300 DPI** prontos para impressão e recorte.

![Python](https://img.shields.io/badge/Python_3.10+-3776AB?style=flat-square&logo=python&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/CustomTkinter-1F6AA5?style=flat-square)
![Pillow](https://img.shields.io/badge/Pillow-Imaging-0EA5E9?style=flat-square)
![ReportLab](https://img.shields.io/badge/ReportLab-PDF_300_DPI-EF4444?style=flat-square)
![PyInstaller](https://img.shields.io/badge/PyInstaller-.EXE_Offline-10B981?style=flat-square)

</div>

---

## 💡 Por que esta ferramenta facilita tanto o dia a dia?

Em ações de engajamento, endomarketing e confraternizações de fim de ano, montar dezenas de bonecos personalizados com fotos de colaboradores manualmente em editores gráficos consome horas e gera erros frequentes de alinhamento frente e verso na hora da impressão.

Com o **NatalBonecos**, **qualquer colaborador — sem nenhum conhecimento técnico ou de design** — apenas arrasta as fotos para a tela, ajusta o enquadramento com o mouse e exporta um PDF pronto para imprimir frente e verso com alinhamento milimétrico.

---

## ✨ Principais Funcionalidades

- **Grade 2x2 com Drag & Drop:** 4 slots independentes com arrastar e soltar imagens (`.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.tiff`) ou seleção por clique.
- **12 Opções de Templates Combináveis:** 4 personagens base (**Papai Noel**, **Duende**, **Grinch** e **Árvore de Natal**), cada um disponível na versão com foto e nas versões com mensagens festivas (**"Boas festas !"** e **"Feliz Natal !"**), permitindo repetir ou misturar personagens livremente.
- **Editor Interativo Duplo (`Foto` e `Molde`):**
  - **Modo Foto:** arraste livre, zoom, rotação (`-30°` a `+30°`), espelhamento horizontal e correção automática de orientação EXIF de fotos de celular.
  - **Modo Molde:** ajuste fino de posição, largura, altura e zoom proporcional da abertura oval do rosto com guia tracejada ao vivo.
- **Pré-visualização Frente & Verso (Espelhado):** alternância instantânea para conferência visual antes de imprimir; nos templates com texto, o boneco espelha para alinhar o recorte enquanto a mensagem continua legível da esquerda para a direita.
- **Exportação PDF Vetorial de Alta Resolução (300 DPI — ReportLab):**
  - **A4 — 4 por folha (Frente & Verso):** página 1 com `[1, 2 / 3, 4]` e página 2 automaticamente espelhada com colunas trocadas `[2, 1 / 4, 3]` para encaixe exato em impressão duplex (borda longa).
  - **A4 — 1 por folha (Frente & Verso):** 8 páginas centralizadas em tamanho grande.
  - **Guias de Corte Decorativas (~3 mm):** contorno vetorial pontilhado ao redor do boneco inteiro com borda temática natalina (listras, azevinho e estrelas) que disfarça pequenas variações de recorte manual.
- **100% Offline & Portátil:** empacotável em executável único (`.exe` via PyInstaller) sem depender de internet ou banco de dados.

---

## 🗂️ Estrutura do Projeto

```text
NatalBonecos/
├── main.py                            # Interface desktop (CustomTkinter + TkinterDnD2)
├── templates_config.py                # Definição dos 4 templates base + 8 variantes com texto e máscaras ovais
├── image_composer.py                  # Motor Pillow (EXIF, máscara oval suavizada, composição e verso espelhado)
├── pdf_exporter.py                    # Exportador ReportLab A4 300 DPI com alinhamento duplex e guias vetoriais
├── templates/                         # Artes PNG RGBA dos 4 personagens
│   ├── papai_noel.png
│   ├── duende.png
│   ├── grinch.png
│   └── arvore.png
├── assets/
│   └── icon.png                       # Ícone do aplicativo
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
pyinstaller --onefile --windowed --name NatalBonecos --add-data "templates;templates" main.py
```

---

## 📄 Documentação Técnica

Consulte [`ESTRUTURA_E_REGRAS_DE_NEGOCIO.txt`](ESTRUTURA_E_REGRAS_DE_NEGOCIO.txt) para detalhes completos de arquitetura, coordenadas das máscaras e regras de negócio.
