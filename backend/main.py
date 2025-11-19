import os
import sqlite3
from typing import Optional, List, Dict, Any
import sys
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from g_api_view.core.request import send_request_to_gemini_api, list_models_api, register_user_api, clear_user_context_api
from g_api_view.core.settings import GENERATE_ENDPOINT_URL, USER_ID, PASSWORD, BASE_SERVER_URL
import time


DB_PATH = os.path.join(os.path.dirname(__file__), "analytics.db")

# Для импорта sentence_extractor из корня проекта
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))
try:
    from sentence_extractor import extract_sentence_text
except Exception as e:
    print("[STARTUP][WARN] Не удалось импортировать sentence_extractor:", e)


class AnalyzeRequest(BaseModel):
    text: str = Field(..., description="Текст приговора или его фрагмент")


class CaseRecord(BaseModel):
    id: int
    source_name: Optional[str]
    article: str
    genders: List[str]
    aggravating: List[str]
    mitigating: List[str]
    means: List[str]
    service_position_abuse: bool = False  # Использование служебного положения
    raw_excerpt: str
    created_at: str


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_name TEXT,
            article TEXT,
            genders TEXT,
            aggravating TEXT,
            mitigating TEXT,
            means TEXT,
            service_position_abuse INTEGER DEFAULT 0,
            raw_excerpt TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    # Миграция: добавляем колонку если её нет
    try:
        cursor.execute("ALTER TABLE cases ADD COLUMN service_position_abuse INTEGER DEFAULT 0")
        print("[DB] Добавлена колонка service_position_abuse")
    except sqlite3.OperationalError:
        pass  # Колонка уже существует
    conn.commit()
    conn.close()


# Канонические списки и словарь синонимов
CANON_MEANS = {
    "malware": ["вредоносное ПО", "вредоносная программа", "malware", "вирус", "троян", "ransomware"],
    "phishing": ["фишинг", "phishing", "фишинговая рассылка", "фишинговое письмо"],
    "bruteforce": ["bruteforce", "перебор паролей", "брутфорс"],
    "social_engineering": ["социальная инженерия", "social engineering", "обман", "выведывание данных"],
    "sql_injection": ["sql injection", "sql-инъекция", "sql инъекции", "инъекции sql"],
    "remote_access_tools": ["rаt", "remote access", "удалённый доступ", "anydesk", "radmin", "teamviewer"],
    "exploit": ["эксплойт", "exploit", "уязвимость", "CVE"],
}

CANON_CIRCUMSTANCES_AGGR = {
    "group_conspiracy": ["группой по предварительному сговору", "группа по сговору", "организованная группа"],
    "recidivism": ["рецидив", "судимость", "ранее судим"],
    "significant_damage": ["значительный ущерб", "крупный ущерб"],
}

CANON_CIRCUMSTANCES_MITIG = {
    "confession": ["явка с повинной", "признал вину", "полное признание"],
    "minor_child": ["малолетние дети", "несовершеннолетний ребёнок", "иждивенцы"],
    "cooperation": ["содействие следствию", "активное содействие"],
    "repentance": ["раскаяние", "сожаление о содеянном"],
}


def get_existing_terms_from_db() -> Dict[str, List[str]]:
    """Получает уникальные термины из БД для использования в нормализации"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    def get_unique(field: str) -> List[str]:
        cursor.execute(f"SELECT DISTINCT {field} FROM cases WHERE article='272' AND {field} IS NOT NULL AND {field} != ''")
        rows = cursor.fetchall()
        unique_terms = set()
        for (val,) in rows:
            for item in [x.strip() for x in (val or "").split(",") if x.strip()]:
                unique_terms.add(item)
        return sorted(list(unique_terms))
    
    terms = {
        "means": get_unique("means"),
        "aggravating": get_unique("aggravating"),
        "mitigating": get_unique("mitigating"),
    }
    conn.close()
    return terms


def filter_service_position_from_means(means: List[str]) -> tuple:
    """
    Удаляет упоминания служебного положения из списка средств и возвращает:
    - отфильтрованный список средств
    - флаг использования служебного положения
    """
    # Расширенный список ключевых слов и фраз
    service_phrases = [
        'служебное положение', 'должностное положение', 
        'служебные полномочия', 'должностные полномочия',
        'использование служебного', 'использование должностного',
        'используя служебное', 'используя должностное',
        'злоупотребление служебным', 'злоупотребление должностным',
        'в связи с исполнением', 'используя свои', 'используя свои должностные',
        'используя свои служебные', 'в связи со служебным', 'в связи с должностным',
        'служебным положением', 'должностным положением',
        'свои служебные', 'свои должностные', 'свои полномочия'
    ]
    
    service_keywords = [
        'служебное', 'должностное', 'положение', 'полномочия', 
        'должностные', 'служебные', 'должность', 'служба'
    ]
    
    filtered_means = []
    has_service_position = False
    
    for mean in means:
        if not mean or not mean.strip():
            continue
        mean_lower = mean.lower().strip()
        
        # Сначала проверяем фразы (более точные совпадения)
        found_phrase = any(phrase in mean_lower for phrase in service_phrases)
        
        # Затем проверяем ключевые слова (если фраза не найдена)
        found_keyword = False
        if not found_phrase:
            # Проверяем ключевые слова как отдельные слова
            words = mean_lower.split()
            for word in words:
                # Убираем знаки препинания
                clean_word = word.strip('.,!?;:()[]{}')
                if clean_word in service_keywords:
                    found_keyword = True
                    break
            # Также проверяем как подстроку, но только для длинных ключевых слов
            if not found_keyword:
                for kw in service_keywords:
                    if len(kw) >= 8 and kw in mean_lower:  # Для длинных слов (положение, полномочия)
                        found_keyword = True
                        break
        
        if found_phrase or found_keyword:
            has_service_position = True
            print(f"[FILTER] Удалено из средств (служебное положение): '{mean}' -> флаг установлен")
            continue  # Пропускаем это средство
        filtered_means.append(mean)
    
    if has_service_position:
        print(f"[FILTER] Обнаружено служебное положение. Флаг установлен в True")
    
    return filtered_means, has_service_position


def normalize(tokens: List[str], mapping: Dict[str, List[str]], existing_from_db: Optional[List[str]] = None) -> List[str]:
    """Нормализует токены, используя mapping и существующие термины из БД"""
    normalized: List[str] = []
    low_tokens = [t.strip().lower() for t in tokens if t and t.strip()]
    
    # Используем существующие термины из БД для поиска похожих
    existing_lower = [e.lower() for e in (existing_from_db or [])]
    
    for canon, synonyms in mapping.items():
        for t in low_tokens:
            if t == canon or any(s in t for s in synonyms):
                if canon not in normalized:
                    normalized.append(canon)
                    break
    
    # Проверяем по существующим терминам из БД (fuzzy match)
    for t in low_tokens:
        matched = False
        for existing in existing_lower:
            # Простой fuzzy: если токен содержит существующий или наоборот
            if t in existing or existing in t:
                # Находим оригинальное значение (не lowercase)
                for orig in existing_from_db or []:
                    if orig.lower() == existing:
                        if orig not in normalized:
                            normalized.append(orig)
                            matched = True
                            break
                if matched:
                    break
        
        # Если не нашли в существующих, добавляем как есть (если не было в mapping)
        if not matched and not any(t == c.lower() or any(s in t for s in syns) for c, syns in mapping.items()):
            if t not in [n.lower() for n in normalized]:
                normalized.append(t)
    
    return normalized


def build_prompt_with_context(existing_terms: Dict[str, List[str]]) -> str:
    """Строит промпт с контекстом из существующих терминов в БД"""
    base = (
        "Ты — юридический аналитик. Тебе дан фрагмент приговора по уголовному делу. "
        "Определи, относится ли дело к ст. 272 УК РФ (неправомерный доступ к компьютерной информации). "
        "Если нет — верни article='not_272'. Если да — заполни структуру JSON строго по схеме: "
        "{article: '272', genders: string[], aggravating: string[], mitigating: string[], means: string[], service_position_abuse: boolean}.\n\n"
    )
    
    context_parts = []
    if existing_terms.get("means"):
        # Фильтруем служебное положение из списка средств
        filtered_means = [m for m in existing_terms['means'] if not any(word in m.lower() for word in ['служебное', 'должностное', 'положение', 'полномочия'])]
        if filtered_means:
            context_parts.append(f"Известные СРЕДСТВА совершения из базы данных: {', '.join(filtered_means[:50])}.")
            context_parts.append("При определении средств старайся использовать уже существующие термины из этого списка или их синонимы.\n")
    
    if existing_terms.get("aggravating"):
        context_parts.append(f"Известные ОТЯГЧАЮЩИЕ обстоятельства: {', '.join(existing_terms['aggravating'][:50])}.")
        context_parts.append("Используй похожие формулировки, если они есть в списке.\n")
    
    if existing_terms.get("mitigating"):
        context_parts.append(f"Известные СМЯГЧАЮЩИЕ обстоятельства: {', '.join(existing_terms['mitigating'][:50])}.")
        context_parts.append("Используй похожие формулировки, если они есть в списке.\n")
    
    if context_parts:
        base += "\nКОНТЕКСТ ИЗ БАЗЫ ДАННЫХ:\n" + " ".join(context_parts) + "\n"
    
    base += (
        "genders — массив значений из ['male','female','unknown'] по каждому упомянутому подсудимому.\n"
        "aggravating/mitigating — списки текстовых формулировок из приговора (краткие).\n"
        "means — перечисли средства/способы совершения: ПО, техники (фишинг, брутфорс, RAT, SQL-инъекция и т.п.). "
        "ВАЖНО: НЕ включай в means упоминания служебного/должностного положения — это отдельное поле.\n"
        "service_position_abuse — булево значение (true/false): было ли использовано служебное/должностное положение для совершения преступления.\n"
        "Отвечай только JSON без пояснений."
    )
    return base


PROMPT_272_BASE = (
    "Ты — юридический аналитик. Тебе дан фрагмент приговора по уголовному делу. "
    "Определи, относится ли дело к ст. 272 УК РФ (неправомерный доступ к компьютерной информации). "
    "Если нет — верни article='not_272'. Если да — заполни структуру JSON строго по схеме: "
    "{article: '272', genders: string[], aggravating: string[], mitigating: string[], means: string[], service_position_abuse: boolean}. "
    "genders — массив значений из ['male','female','unknown'] по каждому упомянутому подсудимому. "
    "aggravating/mitigating — списки текстовых формулировок из приговора (краткие). "
    "means — перечисли средства/способы совершения: ПО, техники (фишинг, брутфорс, RAT, SQL-инъекция и т.п.). "
    "ВАЖНО: НЕ включай в means упоминания служебного/должностного положения — это отдельное поле.\n"
    "service_position_abuse — булево значение (true/false): было ли использовано служебное/должностное положение для совершения преступления.\n"
    "Отвечай только JSON без пояснений."
)


app = FastAPI(title="УК РФ 272 — Аналитика приговоров")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    print("[STARTUP] Инициализация БД...")
    init_db()
    # Быстрая проверка доступности g_api_server (печать в консоль)
    try:
        print("[STARTUP] Проверка связи с g_api_server...", GENERATE_ENDPOINT_URL)
        models = list_models_api(os.getenv('BASE_SERVER_URL'))
        print("[STARTUP] list_models:")
        import json as _json
        print(_json.dumps(models, indent=2, ensure_ascii=False))
    except Exception as e:
        print("[STARTUP][WARN] Не удалось получить список моделей:", e)
    try:
        reg = register_user_api(os.getenv('BASE_SERVER_URL'), int(USER_ID), str(PASSWORD))
        print("[STARTUP] register:")
        import json as _json
        print(_json.dumps(reg, indent=2, ensure_ascii=False))
    except Exception as e:
        print("[STARTUP][WARN] Регистрация пользователя не удалась:", e)


def call_llm_analyze(text: str, system_instruction: Optional[str] = None, max_retries: int = 5) -> Dict[str, Any]:
    """
    Вызывает LLM с обработкой ошибки 429 (перегрузка API).
    При ошибке очищает контекст и повторяет попытку.
    """
    uid = int(USER_ID) if USER_ID is not None and str(USER_ID).isdigit() else 0
    prompt = system_instruction or PROMPT_272_BASE
    
    for attempt in range(1, max_retries + 1):
        print(f"[ANALYZE] Попытка {attempt}/{max_retries}, uid={uid}")
        print("[ANALYZE] Используется промпт длиной:", len(prompt), "символов")
        
        result = send_request_to_gemini_api(
            server_url=GENERATE_ENDPOINT_URL,
            user_id=uid,
            password=str(PASSWORD),
            model_name="Gemini 2.5 Flash",
            text=text,
            system_instruction=prompt,
            flag_search=False,
            file_paths=[],
        )
        
        print("[ANALYZE] Ответ от g_api_server:")
        import json as _json
        try:
            print(_json.dumps(result, indent=2, ensure_ascii=False))
        except Exception:
            print(result)

        # Проверяем на ошибку перегрузки (429)
        if result and isinstance(result, dict):
            detail = result.get("detail", "")
            error = result.get("error", "")
            
            is_429_error = (
                "429" in str(detail) or 
                "429" in str(error) or
                "RESOURCE_EXHAUSTED" in str(detail).upper() or
                "RESOURCE_EXHAUSTED" in str(error).upper() or
                "перегружено" in str(detail).lower() or
                "перегружено" in str(error).lower()
            )
            
            if is_429_error:
                print(f"[ANALYZE][WARN] Обнаружена ошибка 429 (перегрузка API) на попытке {attempt}")
                if attempt < max_retries:
                    print("[ANALYZE] Очищаю контекст пользователя и повторяю запрос...")
                    try:
                        clear_result = clear_user_context_api(
                            base_url=BASE_SERVER_URL,
                            user_id=uid,
                            password=str(PASSWORD)
                        )
                        print("[ANALYZE] Контекст очищен:", clear_result)
                    except Exception as e:
                        print(f"[ANALYZE][WARN] Ошибка при очистке контекста: {e}")
                    
                    # Задержка перед повтором (увеличивается с каждой попыткой)
                    wait_time = min(attempt * 2, 10)  # максимум 10 секунд
                    print(f"[ANALYZE] Ожидание {wait_time} секунд перед повтором...")
                    time.sleep(wait_time)
                    continue
                else:
                    raise HTTPException(
                        status_code=429, 
                        detail=f"API перегружено после {max_retries} попыток с очисткой контекста"
                    )

        if not result or not result.get("answer"):
            if attempt < max_retries:
                print(f"[ANALYZE][WARN] Нет ключа 'answer', попытка {attempt}/{max_retries}")
                time.sleep(2)
                continue
            raise HTTPException(status_code=502, detail="LLM не вернул ключ 'answer'")

        raw = str(result.get("answer", ""))
        # Удаляем возможные префиксы [finished]/[continue]/[failure]
        import re, json
        raw = re.sub(r'^\s*\[?(finished|failure|continue)\]?\s*', '', raw, flags=re.IGNORECASE)
        # Снимаем ограждения кодовых блоков ```json ... ```
        raw = re.sub(r'^\s*```(?:json)?', '', raw, flags=re.IGNORECASE).strip()
        raw = re.sub(r'```\s*$', '', raw).strip()
        # Пытаемся вычленить JSON подстроку по первым/последним скобкам
        start = raw.find('{')
        end = raw.rfind('}')
        if start != -1 and end != -1 and end > start:
            candidate = raw[start:end+1]
        else:
            candidate = raw

        try:
            payload = json.loads(candidate)
            print(f"[ANALYZE] Успешно получен ответ на попытке {attempt}")
            return payload
        except Exception as e:
            if attempt < max_retries:
                print(f"[ANALYZE][WARN] Ошибка парсинга JSON на попытке {attempt}, повторяю...")
                time.sleep(2)
                continue
            print("[ANALYZE][ERROR] Не удалось распарсить JSON. Искали в подстроке:")
            print(candidate)
            raise HTTPException(status_code=502, detail=f"Ответ LLM не в формате JSON: {str(e)}")
    
    raise HTTPException(status_code=502, detail="Не удалось получить валидный ответ после всех попыток")


def insert_case(record: Dict[str, Any], raw: str, source_name: Optional[str]) -> int:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO cases (source_name, article, genders, aggravating, mitigating, means, service_position_abuse, raw_excerpt)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            source_name,
            record.get("article") or "unknown",
            ",".join(record.get("genders", [])),
            ",".join(record.get("aggravating", [])),
            ",".join(record.get("mitigating", [])),
            ",".join(record.get("means", [])),
            1 if record.get("service_position_abuse", False) else 0,
            raw,
        ),
    )
    new_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return new_id


def fetch_case(case_id: int) -> Optional[CaseRecord]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, source_name, article, genders, aggravating, mitigating, means, service_position_abuse, raw_excerpt, created_at FROM cases WHERE id = ?",
        (case_id,),
    )
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    
    # Применяем фильтрацию служебного положения при чтении
    raw_means = [x for x in (row[6] or "").split(",") if x]
    filtered_means, detected_service = filter_service_position_from_means(raw_means)
    # Если обнаружено служебное положение в средствах, всегда устанавливаем флаг в True
    # Иначе используем значение из БД
    service_flag = detected_service if detected_service else (bool(row[7]) if row[7] is not None else False)
    
    return CaseRecord(
        id=row[0],
        source_name=row[1],
        article=row[2],
        genders=[x for x in (row[3] or "").split(",") if x],
        aggravating=[x for x in (row[4] or "").split(",") if x],
        mitigating=[x for x in (row[5] or "").split(",") if x],
        means=filtered_means,
        service_position_abuse=service_flag,
        raw_excerpt=row[8] or "",
        created_at=row[9],
    )


@app.post("/analyze")
async def analyze_endpoint(
    text: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    source_name: Optional[str] = Form(None),
):
    if not text and not file:
        raise HTTPException(status_code=400, detail="Нужен text или file")
    content = text
    if file is not None:
        content = (await file.read()).decode("utf-8", errors="ignore")
        if not source_name:
            source_name = file.filename

    # Получаем существующие термины из БД для контекста
    existing_terms = get_existing_terms_from_db()
    print("[ANALYZE] Существующие термины из БД:")
    print(f"  - means: {len(existing_terms.get('means', []))} шт.")
    print(f"  - aggravating: {len(existing_terms.get('aggravating', []))} шт.")
    print(f"  - mitigating: {len(existing_terms.get('mitigating', []))} шт.")
    
    # Строим промпт с контекстом
    prompt_with_context = build_prompt_with_context(existing_terms)
    payload = call_llm_analyze(content, system_instruction=prompt_with_context)

    # нормализация с использованием данных из БД
    genders = [g.lower() for g in payload.get("genders", []) if g]
    aggravating = normalize(
        payload.get("aggravating", []), 
        CANON_CIRCUMSTANCES_AGGR,
        existing_from_db=existing_terms.get("aggravating", [])
    )
    mitigating = normalize(
        payload.get("mitigating", []), 
        CANON_CIRCUMSTANCES_MITIG,
        existing_from_db=existing_terms.get("mitigating", [])
    )
    # Нормализуем средства и удаляем служебное положение
    raw_means = normalize(
        payload.get("means", []), 
        CANON_MEANS,
        existing_from_db=existing_terms.get("means", [])
    )
    # Фильтруем служебное положение из средств и извлекаем флаг
    means, service_position_abuse = filter_service_position_from_means(raw_means)
    # Также проверяем явное поле из ответа LLM
    service_position_abuse = service_position_abuse or payload.get("service_position_abuse", False)

    norm_payload = {
        "article": payload.get("article", "unknown"),
        "genders": genders,
        "aggravating": aggravating,
        "mitigating": mitigating,
        "means": means,
        "service_position_abuse": service_position_abuse,
    }

    new_id = insert_case(norm_payload, content[:5000], source_name)
    norm_payload["id"] = new_id
    norm_payload["source_name"] = source_name
    return norm_payload


@app.get("/cases", response_model=List[CaseRecord])
def list_cases(limit: int = 100, offset: int = 0, article: Optional[str] = None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    base = "SELECT id, source_name, article, genders, aggravating, mitigating, means, service_position_abuse, raw_excerpt, created_at FROM cases"
    params: List[Any] = []
    if article:
        base += " WHERE article = ?"
        params.append(article)
    base += " ORDER BY id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    cursor.execute(base, tuple(params))
    rows = cursor.fetchall()
    conn.close()
    out: List[CaseRecord] = []
    for row in rows:
        # Применяем фильтрацию служебного положения при чтении
        raw_means = [x for x in (row[6] or "").split(",") if x]
        filtered_means, detected_service = filter_service_position_from_means(raw_means)
        # Если обнаружено служебное положение в средствах, всегда устанавливаем флаг в True
        # Иначе используем значение из БД
        service_flag = detected_service if detected_service else (bool(row[7]) if row[7] is not None else False)
        
        out.append(
            CaseRecord(
                id=row[0],
                source_name=row[1],
                article=row[2],
                genders=[x for x in (row[3] or "").split(",") if x],
                aggravating=[x for x in (row[4] or "").split(",") if x],
                mitigating=[x for x in (row[5] or "").split(",") if x],
                means=filtered_means,
                service_position_abuse=service_flag,
                raw_excerpt=row[8] or "",
                created_at=row[9],
            )
        )
    return out


@app.get("/case/{case_id}", response_model=CaseRecord)
def get_case(case_id: int):
    rec = fetch_case(case_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Не найдено")
    return rec


@app.get("/get_existing_terms")
def get_existing_terms():
    """Возвращает уникальные термины из БД для использования в UI"""
    terms = get_existing_terms_from_db()
    return terms


@app.get("/stats")
def get_stats():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM cases WHERE article='272'")
    total_272 = cursor.fetchone()[0]

    cursor.execute("SELECT genders FROM cases WHERE article='272'")
    g_rows = cursor.fetchall()
    gender_counts: Dict[str, int] = {"male": 0, "female": 0, "unknown": 0}
    for (g_str,) in g_rows:
        for g in [x for x in (g_str or "").split(",") if x]:
            if g in gender_counts:
                gender_counts[g] += 1
            else:
                gender_counts[g] = gender_counts.get(g, 0) + 1

    def aggregate(field: str) -> Dict[str, int]:
        cursor.execute(f"SELECT {field} FROM cases WHERE article='272'")
        rows = cursor.fetchall()
        acc: Dict[str, int] = {}
        for (s,) in rows:
            for item in [x for x in (s or "").split(",") if x]:
                acc[item] = acc.get(item, 0) + 1
        return acc

    cursor.execute("SELECT COUNT(*) FROM cases WHERE article='272' AND service_position_abuse = 1")
    service_position_count = cursor.fetchone()[0]

    stats = {
        "total_272": total_272,
        "genders": gender_counts,
        "aggravating": aggregate("aggravating"),
        "mitigating": aggregate("mitigating"),
        "means": aggregate("means"),
        "service_position_abuse_count": service_position_count,
    }
    conn.close()
    return stats


# Запуск: uvicorn backend.main:app --reload --port 8001


@app.post("/process_all")
def process_all(overwrite_parsed: bool = False, limit: Optional[int] = None) -> Dict[str, Any]:
    """
    Проходит по директории `sentences/`, извлекает основной текст в `parsed_sentences/`,
    затем запускает автоматический анализ каждого извлечённого файла через LLM
    и сохраняет результат в БД. Всё логируется в консоль.
    """
    sentences_dir = ROOT_DIR / "sentences"
    parsed_dir = ROOT_DIR / "parsed_sentences"
    if not sentences_dir.exists():
        return {"processed": 0, "inserted": 0, "detail": "Папка sentences не найдена"}

    processed = 0
    inserted = 0
    errors: List[str] = []

    files: List[Path] = []
    for root, _, filenames in os.walk(sentences_dir):
        for name in filenames:
            if name.lower().endswith(".html"):
                files.append(Path(root) / name)
    files.sort()
    if limit is not None:
        files = files[:limit]

    print(f"[PROCESS_ALL] Найдено HTML-файлов: {len(files)}")

    for idx, html_path in enumerate(files, start=1):
        try:
            # Обновляем контекст из БД перед каждым файлом
            existing_terms = get_existing_terms_from_db()
            prompt_with_context = build_prompt_with_context(existing_terms)
            print(f"[PROCESS_ALL] Контекст обновлён из БД для файла {idx}/{len(files)}")
            
            rel_name = html_path.stem + ".txt"
            out_path = parsed_dir / rel_name
            if out_path.exists() and not overwrite_parsed:
                print(f"[PROCESS_ALL] Пропуск извлечения (уже есть): {out_path}")
            else:
                print(f"[PROCESS_ALL] Извлечение: {html_path} -> {out_path}")
                extract_sentence_text(filepath=str(html_path), mode='file', output_filepath=str(out_path))

            # читаем контент и запускаем анализ
            with open(out_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            print(f"[PROCESS_ALL] Анализ {idx}/{len(files)}: {html_path.name}")
            payload = call_llm_analyze(content, system_instruction=prompt_with_context)

            # нормализация с использованием данных из БД
            genders = [g.lower() for g in payload.get("genders", []) if g]
            aggravating = normalize(
                payload.get("aggravating", []), 
                CANON_CIRCUMSTANCES_AGGR,
                existing_from_db=existing_terms.get("aggravating", [])
            )
            mitigating = normalize(
                payload.get("mitigating", []), 
                CANON_CIRCUMSTANCES_MITIG,
                existing_from_db=existing_terms.get("mitigating", [])
            )
            # Нормализуем средства и удаляем служебное положение
            raw_means = normalize(
                payload.get("means", []), 
                CANON_MEANS,
                existing_from_db=existing_terms.get("means", [])
            )
            # Фильтруем служебное положение из средств и извлекаем флаг
            means, service_position_abuse = filter_service_position_from_means(raw_means)
            # Также проверяем явное поле из ответа LLM
            service_position_abuse = service_position_abuse or payload.get("service_position_abuse", False)

            norm_payload = {
                "article": payload.get("article", "unknown"),
                "genders": genders,
                "aggravating": aggravating,
                "mitigating": mitigating,
                "means": means,
                "service_position_abuse": service_position_abuse,
            }
            new_id = insert_case(norm_payload, content[:5000], html_path.name)
            inserted += 1
            print(f"[PROCESS_ALL] Сохранено дело id={new_id}, файл={html_path.name}")
        except Exception as e:
            msg = f"[PROCESS_ALL][ERROR] {html_path.name}: {e}"
            print(msg)
            errors.append(msg)
        finally:
            processed += 1

    return {"processed": processed, "inserted": inserted, "errors": errors}


@app.post("/migrate_service_position")
def migrate_service_position() -> Dict[str, Any]:
    """
    Миграция существующих данных: очищает средства от упоминаний служебного положения
    и проставляет флаг service_position_abuse в БД
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Получаем все записи
    cursor.execute("SELECT id, means, service_position_abuse FROM cases")
    rows = cursor.fetchall()
    
    updated = 0
    errors = []
    
    for row in rows:
        case_id, means_str, current_flag = row
        try:
            raw_means = [x for x in (means_str or "").split(",") if x]
            filtered_means, detected_service = filter_service_position_from_means(raw_means)
            
            # Если обнаружено служебное положение в средствах, всегда устанавливаем флаг в True
            # Иначе сохраняем текущее значение из БД
            new_flag = detected_service if detected_service else (bool(current_flag) if current_flag is not None else False)
            
            # Обновляем только если что-то изменилось
            old_flag = bool(current_flag) if current_flag is not None else False
            if filtered_means != raw_means or new_flag != old_flag:
                cursor.execute(
                    "UPDATE cases SET means = ?, service_position_abuse = ? WHERE id = ?",
                    (",".join(filtered_means), 1 if new_flag else 0, case_id)
                )
                updated += 1
                print(f"[MIGRATE] Обновлено дело id={case_id}: средства={len(filtered_means)} (было {len(raw_means)}), флаг={new_flag}")
        except Exception as e:
            errors.append(f"Ошибка при обработке дела id={case_id}: {e}")
            print(f"[MIGRATE][ERROR] Дело id={case_id}: {e}")
    
    conn.commit()
    conn.close()
    
    return {
        "total": len(rows),
        "updated": updated,
        "errors": errors
    }


