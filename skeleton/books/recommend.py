"""
F1005 도서 추천 알고리즘

1) 도서 텍스트(제목 + 부제 + 분류 + 저자 + 소개) 를 벡터로 변환한다.
   - GMS_KEY 가 있으면 OpenAI `text-embedding-3-small` 임베딩(1536차원)을 사용한다.
     임베딩은 한 번 계산 후 `books/cache/embeddings.json` 에 저장하여 재사용한다.
   - 키가 없거나 API 호출에 실패하면 문자 bi-gram TF-IDF 벡터로 대체한다(오프라인 동작).
2) 코사인 유사도로 대상 도서와 가장 가까운 도서를 찾는다.
3) 사용자 맞춤 추천은 사용자가 쓴 쓰레드 / 좋아요한 쓰레드의 도서 벡터를 평균 낸
   "취향 벡터" 와 각 도서의 유사도를 구하고, 관심 장르에 해당하면 가산점을 준다.
"""
import hashlib
import json
import math
import os
import re
from collections import Counter
from pathlib import Path

from django.conf import settings

from .models import Book

EMBEDDING_MODEL = "text-embedding-3-small"
CACHE_PATH = Path(settings.BASE_DIR) / "books" / "cache" / "embeddings.json"
GENRE_BONUS = 0.05

# 프로세스 내 메모리 캐시
_vectors = None
_method = None


# ---------------------------------------------------------------------------
# 텍스트 / 벡터 유틸
# ---------------------------------------------------------------------------
def book_text(book):
    return " ".join([
        book.title,
        book.subTitle or "",
        book.category.name,
        book.author,
        (book.description or "")[:1500],
    ])


def text_hash(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def cosine(a, b):
    """dense(list) 또는 sparse(dict) 벡터 모두 지원"""
    if isinstance(a, dict):
        if len(a) > len(b):
            a, b = b, a
        dot = sum(v * b.get(k, 0.0) for k, v in a.items())
        na = math.sqrt(sum(v * v for v in a.values()))
        nb = math.sqrt(sum(v * v for v in b.values()))
    else:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
    if not na or not nb:
        return 0.0
    return dot / (na * nb)


def mean_vector(vectors):
    vectors = list(vectors)
    if not vectors:
        return None
    if isinstance(vectors[0], dict):
        acc = Counter()
        for v in vectors:
            acc.update(v)
        return {k: val / len(vectors) for k, val in acc.items()}
    dim = len(vectors[0])
    return [sum(v[i] for v in vectors) / len(vectors) for i in range(dim)]


# ---------------------------------------------------------------------------
# 1. 임베딩 (GMS / OpenAI)
# ---------------------------------------------------------------------------
def _load_cache():
    if CACHE_PATH.exists():
        try:
            return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {}


def _save_cache(cache):
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache), encoding="utf-8")


def _embedding_vectors(books):
    api_key = os.getenv("GMS_KEY")
    base_url = os.getenv("GMS_URL")
    if not api_key:
        return None

    cache = _load_cache()  # { book_pk: {"hash": ..., "vector": [...]} }
    texts = {b.pk: book_text(b) for b in books}
    missing = [
        pk for pk, t in texts.items()
        if str(pk) not in cache or cache[str(pk)]["hash"] != text_hash(t)
    ]

    if missing:
        from openai import OpenAI

        client = OpenAI(api_key=api_key, base_url=base_url)
        batch_size = 100
        for i in range(0, len(missing), batch_size):
            chunk = missing[i:i + batch_size]
            response = client.embeddings.create(
                model=EMBEDDING_MODEL,
                input=[texts[pk] for pk in chunk],
                encoding_format="float",
            )
            for pk, item in zip(chunk, response.data):
                cache[str(pk)] = {"hash": text_hash(texts[pk]), "vector": item.embedding}
        _save_cache(cache)

    return {pk: cache[str(pk)]["vector"] for pk in texts}


# ---------------------------------------------------------------------------
# 2. TF-IDF (fallback, 외부 의존성 없음)
# ---------------------------------------------------------------------------
def _tokens(text):
    # 한글은 띄어쓰기/조사 변형이 많아 문자 bi-gram 이 단어 단위보다 견고하다.
    words = re.findall(r"[0-9A-Za-z가-힣]+", text.lower())
    grams = []
    for w in words:
        if len(w) == 1:
            continue
        grams.extend(w[i:i + 2] for i in range(len(w) - 1))
    return grams


def _tfidf_vectors(books):
    tfs = {b.pk: Counter(_tokens(book_text(b))) for b in books}
    n_docs = len(tfs)
    df = Counter()
    for tf in tfs.values():
        df.update(tf.keys())
    idf = {t: math.log((1 + n_docs) / (1 + c)) + 1 for t, c in df.items()}
    vectors = {}
    for pk, tf in tfs.items():
        total = sum(tf.values()) or 1
        vectors[pk] = {t: (c / total) * idf[t] for t, c in tf.items()}
    return vectors


# ---------------------------------------------------------------------------
# 공통
# ---------------------------------------------------------------------------
def get_vectors():
    """(벡터 dict, 사용한 방식) 반환. 결과는 메모리에 캐시한다."""
    global _vectors, _method
    books = list(Book.objects.select_related("category"))
    if _vectors is not None and len(_vectors) == len(books):
        return _vectors, _method

    try:
        vectors = _embedding_vectors(books)
        method = "embedding"
    except Exception as e:  # API 오류 시 오프라인 방식으로 대체
        print(f"[recommend] embedding 실패, TF-IDF 로 대체: {e}")
        vectors = None
    if vectors is None:
        vectors = _tfidf_vectors(books)
        method = "tfidf"

    _vectors, _method = vectors, method
    return vectors, method


def _rank(query_vec, vectors, exclude_pks, top_n, bonus_category_ids=()):
    books = {b.pk: b for b in Book.objects.select_related("category")}
    scored = []
    for pk, vec in vectors.items():
        if pk in exclude_pks or pk not in books:
            continue
        score = cosine(query_vec, vec)
        if books[pk].category_id in bonus_category_ids:
            score += GENRE_BONUS
        scored.append((books[pk], score))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:top_n]


def recommend_similar_books(book, top_n=6):
    vectors, method = get_vectors()
    items = _rank(vectors[book.pk], vectors, {book.pk}, top_n)
    return {"method": method, "items": items}


def recommend_for_user(user, top_n=6):
    vectors, method = get_vectors()

    # 사용자가 관심을 보인 도서: 직접 쓴 쓰레드 + 좋아요 누른 쓰레드
    seen = set(user.thread_set.values_list("book_id", flat=True))
    seen |= set(user.liked_threads.values_list("book_id", flat=True))
    genre_ids = set(user.interested_genres.values_list("pk", flat=True))

    if seen:
        query = mean_vector(vectors[pk] for pk in seen if pk in vectors)
        items = _rank(query, vectors, seen, top_n, genre_ids)
        basis = "activity"
    elif genre_ids:
        # 활동 기록이 없으면 관심 장르 도서 중 평점 높은 순
        qs = (Book.objects.filter(category_id__in=genre_ids)
              .select_related("category").order_by("-customer_review_rank")[:top_n])
        items = [(b, b.customer_review_rank / 10) for b in qs]
        basis = "genre"
    else:
        qs = Book.objects.select_related("category").order_by("-customer_review_rank")[:top_n]
        items = [(b, b.customer_review_rank / 10) for b in qs]
        basis = "popular"

    return {"method": method, "basis": basis, "items": items}
