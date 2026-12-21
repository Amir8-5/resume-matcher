"""Named skills found in resume bullets and job requirements.

Embeddings can't tell that a technology is missing (a resume with Docker scores as high
on "Kubernetes" as one with Kubernetes), so named skills are compared by name. The
dictionary lives in code: no tables, no migration.

Text is split into tokens and looked up as 1-4 word phrases, longest first, so
"React Native" doesn't also count as "React". Names that are also everyday words need
their exact case ("Swift"), and "Go", "R" and "C" need list-like surroundings too.
"""

from __future__ import annotations

import re

# Skill → other spellings. The name itself always counts.
_SKILLS: dict[str, tuple[str, ...]] = {
    # Languages
    "Python": ("python3",),
    "Java": (),
    "JavaScript": ("java script", "ecmascript", "es6"),
    "TypeScript": ("type script",),
    "C++": ("cpp", "c++11", "c++14", "c++17", "c++20"),
    "C#": ("c sharp", "csharp"),
    "Go": ("golang",),
    "R": ("rstudio", "tidyverse"),
    "C": (),
    "Rust": (),
    "Ruby": (),
    "PHP": (),
    "Kotlin": (),
    "Swift": ("swiftui",),
    "Scala": (),
    "Objective-C": (),
    "Perl": (),
    "Haskell": (),
    "Elixir": (),
    "Clojure": (),
    "MATLAB": (),
    "Bash": ("shell scripting", "shell scripts", "bash scripting"),
    "PowerShell": (),
    "Solidity": (),
    "HTML": ("html5",),
    "CSS": ("css3", "sass", "scss", "tailwind", "tailwindcss", "tailwind css"),
    "SQL": ("pl sql", "t sql"),
    # Web and mobile
    "React": ("react.js", "reactjs"),
    "React Native": (),
    "Next.js": ("nextjs",),
    "Redux": (),
    "Vue": ("vue.js", "vuejs"),
    "Angular": ("angularjs", "angular.js"),
    "Svelte": ("sveltekit",),
    "Node.js": ("node", "nodejs", "express.js", "expressjs", "nestjs"),
    "Django": (),
    "Flask": (),
    "FastAPI": ("fast api",),
    "Ruby on Rails": ("rails", "ror"),
    "Spring": ("spring boot", "springboot", "spring framework", "spring mvc"),
    ".NET": ("dotnet", ".net core", "asp.net"),
    "Laravel": (),
    "GraphQL": ("graph ql",),
    "REST APIs": (
        "rest api",
        "rest",
        "restful",
        "restful api",
        "restful apis",
        "restful services",
    ),
    "gRPC": ("protobuf", "protocol buffers"),
    "iOS": (),
    "Android": ("jetpack compose",),
    "Flutter": (),
    "Webpack": (),
    "Accessibility": ("wcag", "a11y", "web accessibility"),
    # Data stores
    "PostgreSQL": ("postgres", "psql"),
    "MySQL": ("mariadb",),
    "SQL Server": ("mssql", "ms sql", "microsoft sql server"),
    "Oracle Database": ("oracle db", "oracle sql"),
    "SQLite": (),
    "MongoDB": ("mongo",),
    "NoSQL": ("no sql",),
    "Redis": (),
    "Cassandra": (),
    "DynamoDB": ("dynamo db",),
    "Elasticsearch": ("elastic search", "opensearch"),
    "Neo4j": (),
    "Vector databases": ("vector database", "pgvector", "pinecone", "weaviate", "faiss", "milvus"),
    # Data
    "Snowflake": (),
    "BigQuery": ("big query",),
    "Redshift": (),
    "Databricks": ("delta lake",),
    "Spark": ("apache spark", "pyspark"),
    "Hadoop": ("hdfs", "mapreduce"),
    "Hive": ("apache hive",),
    "Trino": ("presto",),
    "Flink": ("apache flink",),
    "Kafka": ("apache kafka",),
    "RabbitMQ": (),
    "Airflow": ("apache airflow",),
    "dbt": (),
    "ETL": ("elt", "etl pipelines"),
    "Tableau": (),
    "Looker": ("lookml",),
    "Power BI": ("powerbi",),
    "Excel": ("microsoft excel", "ms excel"),
    "Google Sheets": (),
    "Amplitude": (),
    "Mixpanel": (),
    "Google Analytics": (),
    "A/B testing": ("a b tests", "a b test", "ab testing", "split testing"),
    # ML
    "Machine learning": ("ml models", "deep learning", "ai ml"),
    "PyTorch": (),
    "TensorFlow": ("tensor flow", "keras"),
    "scikit-learn": ("sklearn",),
    "pandas": (),
    "NumPy": (),
    "NLP": ("natural language processing",),
    "Computer vision": ("opencv",),
    "LLMs": ("llm", "large language model", "large language models", "langchain", "rag"),
    "MLOps": ("mlflow", "sagemaker", "kubeflow", "vertex ai"),
    "AI coding tools": (
        "copilot",
        "github copilot",
        "claude code",
        "ai coding tools",
        "ai coding agents",
        "ai assisted development",
    ),
    # Cloud and operations
    "AWS": ("amazon web services", "ec2", "s3", "aws lambda", "ecs"),
    "Google Cloud": ("gcp", "google cloud platform"),
    "Azure": ("microsoft azure",),
    "Docker": ("docker compose",),
    "Kubernetes": ("k8s", "eks", "gke", "aks", "helm"),
    "Terraform": ("terragrunt",),
    "Infrastructure as code": ("iac", "pulumi", "cloudformation", "cloud formation"),
    "Ansible": (),
    "Jenkins": (),
    "GitHub Actions": (),
    "CircleCI": ("circle ci",),
    "Argo CD": ("argocd",),
    "CI/CD": (
        "continuous integration",
        "continuous delivery",
        "continuous deployment",
        "gitlab ci",
    ),
    "Linux": ("unix", "ubuntu"),
    "Git": (),
    "GitHub": (),
    "Prometheus": (),
    "Grafana": (),
    "Datadog": (),
    "Splunk": (),
    "OpenTelemetry": (),
    "Nginx": (),
    "Microservices": ("microservice", "micro services"),
    "Distributed systems": ("distributed system",),
    # Testing
    "Automated testing": ("unit testing", "unit tests", "integration tests", "test automation"),
    "Jest": ("vitest",),
    "Cypress": (),
    "Playwright": (),
    "Selenium": (),
    "pytest": (),
    "JUnit": (),
    # Security and identity
    "OAuth": ("oauth2", "oauth 2.0", "oidc", "openid connect"),
    "SAML": (),
    "SOC 2": ("soc2",),
    "ISO 27001": ("iso27001",),
    "NIST": ("nist csf",),
    "PCI DSS": ("pci",),
    "SIEM": (),
    "Penetration testing": ("pen testing", "pentesting"),
    # Design, product and business tools
    "Figma": (),
    "Adobe Creative Suite": ("photoshop", "illustrator", "adobe creative cloud", "indesign"),
    "Jira": (),
    "Confluence": (),
    "Agile": ("scrum", "kanban"),
    "Salesforce": ("sfdc", "apex"),
    "HubSpot": (),
    "Marketo": (),
    "Zendesk": (),
    "NetSuite": (),
    "Workday": (),
    "SAP": (),
    "SEO": ("search engine optimization",),
    "MEDDIC": ("meddpicc",),
    "GAAP": ("us gaap", "ifrs"),
    "CPA": (),
    # Human languages that postings ask for
    "French": ("bilingual french",),
    "Spanish": (),
    "German": (),
    "Italian": (),
    "Portuguese": (),
    "Japanese": (),
    "Korean": (),
    "Mandarin": ("cantonese",),
}

# Knowing the first shows the others too.
_IMPLIES: dict[str, tuple[str, ...]] = {
    "TypeScript": ("JavaScript",),
    "React": ("JavaScript",),
    "React Native": ("React", "JavaScript"),
    "Next.js": ("React", "JavaScript"),
    "Redux": ("React", "JavaScript"),
    "Vue": ("JavaScript",),
    "Angular": ("TypeScript", "JavaScript"),
    "Svelte": ("JavaScript",),
    "Node.js": ("JavaScript",),
    "Django": ("Python",),
    "Flask": ("Python",),
    "FastAPI": ("Python", "REST APIs"),
    "PyTorch": ("Python", "Machine learning"),
    "TensorFlow": ("Machine learning",),
    "scikit-learn": ("Python", "Machine learning"),
    "pandas": ("Python",),
    "NumPy": ("Python",),
    "NLP": ("Machine learning",),
    "Computer vision": ("Machine learning",),
    "MLOps": ("Machine learning",),
    "pytest": ("Python", "Automated testing"),
    "Jest": ("JavaScript", "Automated testing"),
    "Cypress": ("Automated testing",),
    "Playwright": ("Automated testing",),
    "Selenium": ("Automated testing",),
    "JUnit": ("Java", "Automated testing"),
    "Ruby on Rails": ("Ruby",),
    "Spring": ("Java",),
    "Laravel": ("PHP",),
    "PostgreSQL": ("SQL",),
    "MySQL": ("SQL",),
    "SQL Server": ("SQL",),
    "Oracle Database": ("SQL",),
    "SQLite": ("SQL",),
    "BigQuery": ("SQL", "Google Cloud"),
    "Snowflake": ("SQL",),
    "Redshift": ("SQL", "AWS"),
    "MongoDB": ("NoSQL",),
    "Cassandra": ("NoSQL",),
    "DynamoDB": ("NoSQL", "AWS"),
    "Terraform": ("Infrastructure as code",),
    "Jenkins": ("CI/CD",),
    "GitHub Actions": ("CI/CD", "GitHub", "Git"),
    "CircleCI": ("CI/CD",),
    "Argo CD": ("CI/CD", "Kubernetes"),
    "GitHub": ("Git",),
}

# Everyday words: only the exact case counts ("Swift", not "a swift reply").
_EXACT_CASE = {
    "Rust",
    "Ruby",
    "Swift",
    "Spark",
    "Spring",
    "Excel",
    "Flask",
    "Hive",
    "REST",
    "Node",
    "Rails",
    "RAG",
    "Amplitude",
    "Workday",
    "Helm",
    "Apex",
    "Presto",
    "Jest",
    "Scala",
    "Bash",
    "SAP",
    "PCI",
    "ELT",
    "Illustrator",
    "Agile",
}
# Even the exact case is ambiguous: these need list-like surroundings.
_LETTER_LIKE = {"Go", "R", "C"}
# "Excel at ...", "Spring 2027": the word after rules the skill out.
_NOT_BEFORE = {
    "excel": {"at", "in"},
    "spring": {"2026", "2027", "2028", "term", "semester"},
    "rest": {"of", "assured"},
    "go": {"above", "beyond", "the", "further", "deep", "live", "ahead", "back", "get"},
    "c": {"suite", "level", "corp"},
    "r": {"d"},
}
_LIST_WORDS = {"in", "or", "and", "with", "using", "like", "as", "of", "including", "languages"}
_LANGUAGE_CONTEXT = {
    "and",
    "or",
    "programming",
    "language",
    "languages",
    "skills",
    "code",
    "codebase",
    "codebases",
    "services",
    "microservices",
    "backend",
    "development",
    "developer",
    "developers",
    "experience",
    "preferred",
    "packages",
}

_TOKEN = re.compile(r"\.?[A-Za-z0-9][A-Za-z0-9+#.]*")
_MAX_WORDS = 4


def _words(text: str) -> list[tuple[str, int, int]]:
    out = []
    for m in _TOKEN.finditer(text):
        word = m.group().rstrip(".")
        # Keep ".NET", but not the dot of "...and".
        start = m.start()
        if word.startswith(".") and word.lower() != ".net":
            word, start = word[1:], start + 1
        out.append((word, start, start + len(word)))
    return out


def _phrase(text: str) -> str:
    return " ".join(w.lower() for w, _, _ in _words(text))


def _build_lookup() -> dict[str, str]:
    lookup: dict[str, str] = {}
    for name, aliases in _SKILLS.items():
        for spelling in (name, *aliases):
            key = _phrase(spelling)
            if lookup.setdefault(key, name) != name:
                raise ValueError(f"{spelling!r} belongs to both {lookup[key]} and {name}")
    return lookup


_LOOKUP = _build_lookup()
_EXACT = {_phrase(w): w for w in _EXACT_CASE}
_LETTERS = {w.lower(): w for w in _LETTER_LIKE}


def _allowed(text: str, words: list[tuple[str, int, int]], i: int) -> bool:
    """Whether the single ambiguous word at `i` really names a skill."""
    word, start, end = words[i]
    key = word.lower()
    following = words[i + 1][0].lower() if i + 1 < len(words) else ""
    if following in _NOT_BEFORE.get(key, ()):
        return False
    if key in _EXACT and word != _EXACT[key]:
        return False
    if key not in _LETTERS:
        return True
    if word != _LETTERS[key]:
        return False
    before = text[words[i - 1][2] if i else 0 : start]
    after = text[end : words[i + 1][1] if i + 1 < len(words) else len(text)]
    if "&" in before or "&" in after or after.startswith(("-", "'", "’")) or before.endswith("-"):
        return False
    previous = words[i - 1][0] if i else ""
    if len(previous) == 1 and previous.isalpha() and previous not in _LETTER_LIKE:
        return False  # "Series A, B, C"
    if key == "go" and following == "to" and i + 2 < len(words):
        if words[i + 2][0].lower() == "market":
            return False
    if following in _LANGUAGE_CONTEXT or previous.lower() in _LIST_WORDS or len(words) == 1:
        return True
    if re.search(r"[,/;)|•.]", after) or not following:
        return bool(before.strip()) or bool(after.strip(" ."))
    return False


def find_skills(text: str) -> frozenset[str]:
    """The dictionary skills a text names (not what they imply)."""
    words = _words(text)
    found: set[str] = set()
    i = 0
    while i < len(words):
        step = 1
        for n in range(min(_MAX_WORDS, len(words) - i), 0, -1):
            name = _LOOKUP.get(" ".join(w.lower() for w, _, _ in words[i : i + n]))
            if name is not None and (n > 1 or _allowed(text, words, i)):
                found.add(name)
                step = n
                break
        i += step
    return frozenset(found)


def shows(found: frozenset[str]) -> frozenset[str]:
    """`found` plus every skill it implies (FastAPI shows Python)."""
    return found.union(*(_IMPLIES.get(name, ()) for name in found))
