
# 💬 CHATBOT_SECTORIEL_MERM

## 🧠 Présentation du projet

Le **projet de Base de Connaissances Sectorielle (CHATBOT_SECTORIEL_MERM)** a pour objectif de mettre en place un **assistant virtuel conversationnel** reposant sur un **référentiel unique et structuré d’informations sectorielles**.
Ce dispositif permet d’assurer une **cohérence accrue des messages institutionnels**, d’améliorer la **qualité des décisions publiques** et de renforcer la **collaboration entre acteurs** du secteur concerné.

Le chatbot repose sur des technologies d’**intelligence artificielle** et de **traitement automatique du langage naturel (NLP)**, lui permettant de comprendre les requêtes exprimées en langage courant et d’y répondre de manière **contextualisée, pertinente et sourcée**.

---

## 🎯 Objectifs spécifiques

* Centraliser l’information sectorielle dans une **base de connaissances unifiée** ;
* Fournir aux utilisateurs un **accès rapide à des réponses fiables et vérifiables** ;
* Automatiser une partie de la **recherche d’informations et de l’aide à la décision** ;
* Garantir la **cohérence et la traçabilité** des réponses produites ;
* Favoriser une **communication institutionnelle harmonisée**.

---

## 📂 Organisation des fichiers

```
CHATBOT_SECTORIEL_MERM/
│
├── chat.py                  # Interface conversationnelle principale du chatbot
├── scrap_index_store.py     # Script de collecte, traitement et indexation des données
├── requirements.txt         # Dépendances logicielles nécessaires à l’exécution
└── README.md                # Présente la description et l’usage du projet
```

---

## ⚙️ Fonctionnalités principales

* **Scraping et intégration des sources d’information** : récupération automatique de contenus institutionnels et sectoriels ;
* **Indexation sémantique** : structuration des données pour permettre une recherche intelligente par similarité de sens ;
* **Dialogue en langage naturel** : interprétation des requêtes des utilisateurs et formulation de réponses adaptées ;
* **Références et traçabilité** : les réponses générées s’appuient sur des sources identifiées et consultables ;
* **Mise à jour dynamique** : possibilité d’enrichir la base de connaissances au fil du temps.

---

## 🧩 Environnement technique

### Prérequis

* **Python 3.9 ou version ultérieure**
* Gestionnaire de paquets **pip**

### Dépendances principales (définies dans `requirements.txt`)

* `langchain` : gestion du raisonnement et de la mémoire conversationnelle
* `openai` ou `ollama` : moteur d’intelligence conversationnelle (LLM)
* `faiss` ou `chroma` : moteur d’indexation et de recherche vectorielle
* `beautifulsoup4`, `requests` : extraction et traitement des contenus web

---

## 🚀 Installation et configuration

1. **Télécharger le dossier du projet** et le placer dans l’environnement de travail souhaité.

2. **Créer un environnement virtuel (optionnel mais recommandé)**

   ```bash
   python -m venv venv
   source venv/bin/activate        # macOS / Linux
   venv\Scripts\activate           # Windows
   ```

3. **Installer les dépendances**

   ```bash
   pip install -r requirements.txt
   ```

4. **Configurer les accès au moteur d’IA**
   Créer un fichier `.env` à la racine du projet avec la clé d’API correspondante :

   ```bash
   OPENAI_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```

---

## 🧮 Utilisation

### 1️⃣ Création ou mise à jour de la base de connaissances

Exécuter le module d’indexation :

```bash
python scrap_index_store.py
```

Ce script collecte les données, nettoie les textes et construit une base de recherche vectorielle.

### 2️⃣ Lancer le chatbot

Démarrer le chatbot avec :

```bash
python chat.py
```

Une fois exécuté, l’assistant est prêt à répondre aux requêtes en langage naturel sur les thématiques disponibles.

---

## 🧱 Architecture fonctionnelle

```
           ┌────────────────────────────┐
           │  Sources documentaires     │
           │  (sites, rapports, textes) │
           └────────────┬───────────────┘
                        │
                        ▼
           ┌────────────────────────────┐
           │ scrap_index_store.py       │
           │ - Collecte et traitement   │
           │ - Indexation vectorielle   │
           └────────────┬───────────────┘
                        │
                        ▼
           ┌────────────────────────────┐
           │ chat.py                    │
           │ - Interaction utilisateur  │
           │ - Génération de réponses   │
           │ - Référencement des sources│
           └────────────────────────────┘
```

---

## 🔒 Sécurité et confidentialité

* Les données intégrées dans la base de connaissances doivent être **validées et autorisées à la diffusion**.
* Les clés d’API et informations sensibles doivent être conservées dans le fichier `.env`, **non partagé publiquement**.
* Les échanges utilisateurs ne sont pas conservés par défaut, sauf configuration spécifique à des fins d’audit interne.

---

## 📅 Perspectives d’évolution

* Déploiement d’une **interface dans Nextcloud** ;
* Intégration d’un **moteur de recherche intelligent** interne ;

* Identification des **cas d'usage** (a venir)


