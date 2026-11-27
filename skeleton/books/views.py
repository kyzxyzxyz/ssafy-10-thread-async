from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import (
    require_http_methods,
    require_safe,
    require_POST,
)
from django.contrib.auth.decorators import login_required

from accounts.models import Category
from .models import Book, Thread, Comment
from .forms import ThreadForm, CommentForm
from .utils import (
    generate_image_with_openai,
)
from .recommend import recommend_similar_books, recommend_for_user


def book_to_dict(book):
    """도서 객체를 JSON 직렬화 가능한 dict 로 변환"""
    return {
        "id": book.pk,
        "title": book.title,
        "author": book.author,
        "cover": book.cover,
        "description": book.description,
        "category": book.category.name,
    }


# Index 페이지 (첫 접속 시 전체 도서 출력)
@require_safe
def index(request):
    categories = Category.objects.all()
    books = Book.objects.all()
    # JS 가 동작하지 않는 환경을 위한 fallback (?category=...)
    category_name = request.GET.get("category")
    if category_name:
        books = books.filter(category__name=category_name)
    context = {
        "categories": categories,
        "books": books,
    }
    return render(request, "books/index.html", context)


# 장르별 필터링 비동기 처리 (F1004)
@require_safe
def filter_category(request):
    category_name = request.GET.get("category", "")
    books = Book.objects.select_related("category")
    # 빈 문자열이면 '전체' 로 간주
    if category_name:
        books = books.filter(category__name=category_name)
    return JsonResponse({
        "category": category_name,
        "books": [book_to_dict(book) for book in books],
    })

@require_safe
def detail(request, book_pk):
    book = Book.objects.get(pk=book_pk)
    context = {
        "book": book,
    }
    return render(request, "books/detail.html", context)

@login_required
@require_http_methods(["GET", "POST"])
def thread_create(request, book_pk):
    book = Book.objects.get(pk=book_pk)
    if request.method == "POST":
        form = ThreadForm(request.POST, request.FILES)
        if form.is_valid():
            thread = form.save(commit=False)
            thread.book = book
            thread.user = request.user
            thread.save()

            # AI 커버 이미지 생성 실패(키 미설정, API 오류 등)가 쓰레드 작성을 막지 않도록 처리
            try:
                generated_image_path = generate_image_with_openai(thread.title, thread.content, book.title, book.author)
            except Exception as e:
                print(f"[thread_create] 커버 이미지 생성 실패: {e}")
                generated_image_path = None
            if generated_image_path:
                thread.cover_img = generated_image_path
                thread.save()
                
            return redirect("books:thread_detail", book.pk, thread.pk)
    else:
        form = ThreadForm()
    context = {
        "form": form,
        "book": book,
    }
    return render(request, "books/thread_create.html", context)


@login_required
@require_safe
def thread_detail(request, book_pk, thread_pk):
    book = Book.objects.get(pk=book_pk)
    thread = Thread.objects.get(pk=thread_pk)
    comment_form = CommentForm()
    context = {
        "book" : book,
        "thread": thread,
        "comment_form" : comment_form,
    }
    return render(request, "books/thread_detail.html", context)



@login_required
@require_http_methods(["GET", "POST"])
def thread_update(request, book_pk, thread_pk):
    book = Book.objects.get(pk=book_pk)
    thread = Thread.objects.get(pk=thread_pk)
    comment_form = CommentForm(request.POST)
    if thread.user == request.user:
        if request.method == "POST":
            form = ThreadForm(request.POST, request.FILES, instance=thread)
            if form.is_valid():
                form.save()  
                return redirect('books:thread_detail', book_pk=book.pk, thread_pk=thread.pk)
        else:
            form = ThreadForm(instance=thread)
    else :
        return redirect('books:index') 
    context = {
        "form": form,
        "book": book,
        "comment_form" : comment_form,
    }
    return render(request, "books/thread_update.html", context)


@login_required
@require_POST
def thread_delete(request, book_pk, thread_pk):
    thread = Thread.objects.get(pk=thread_pk)
    if thread.user == request.user:
        thread.delete()
    return redirect("books:detail", book_pk)


def login_required_json(request):
    """비동기 요청에서 인증되지 않은 사용자에 대한 401 응답"""
    return JsonResponse({"error": "로그인이 필요합니다."}, status=401)


# 쓰레드 좋아요 비동기 처리 (F1002)
@require_POST
def likes(request, book_pk, thread_pk):
    if not request.user.is_authenticated:
        return login_required_json(request)

    thread = get_object_or_404(Thread, pk=thread_pk, book_id=book_pk)
    if thread.likes.filter(pk=request.user.pk).exists():
        thread.likes.remove(request.user)
        is_liked = False
    else:
        thread.likes.add(request.user)
        is_liked = True

    return JsonResponse({
        "is_liked": is_liked,
        "likes_count": thread.likes.count(),
    })


# 쓰레드 댓글 비동기 처리 (F1003)
@require_POST
def create_comment(request, book_pk, thread_pk):
    if not request.user.is_authenticated:
        return login_required_json(request)

    thread = get_object_or_404(Thread, pk=thread_pk, book_id=book_pk)
    form = CommentForm(request.POST)
    if not form.is_valid():
        return JsonResponse({"error": form.errors}, status=400)

    comment = form.save(commit=False)
    comment.thread = thread
    comment.user = request.user
    comment.save()

    return JsonResponse({
        "id": comment.pk,
        "content": comment.content,
        "username": comment.user.username,
        "comments_count": thread.comments.count(),
    }, status=201)


@require_POST
def delete_comment(request, book_pk, comment_pk):
    if not request.user.is_authenticated:
        return login_required_json(request)

    comment = get_object_or_404(Comment, pk=comment_pk, thread__book_id=book_pk)
    # 댓글 작성자만 삭제 가능
    if comment.user != request.user:
        return JsonResponse({"error": "본인이 작성한 댓글만 삭제할 수 있습니다."}, status=403)

    thread = comment.thread
    comment.delete()
    return JsonResponse({
        "id": comment_pk,
        "comments_count": thread.comments.count(),
    })


# 연관 도서 추천 (F1005) - 특정 도서와 유사한 도서
@require_safe
def recommend(request, book_pk):
    book = get_object_or_404(Book, pk=book_pk)
    result = recommend_similar_books(book, top_n=6)
    return JsonResponse({
        "method": result["method"],
        "books": [
            {**book_to_dict(b), "score": round(score, 4)}
            for b, score in result["items"]
        ],
    })


# 연관 도서 추천 (F1005) - 로그인 사용자 맞춤 추천
@require_safe
def recommend_user(request):
    if not request.user.is_authenticated:
        return login_required_json(request)
    result = recommend_for_user(request.user, top_n=6)
    return JsonResponse({
        "method": result["method"],
        "basis": result["basis"],
        "books": [
            {**book_to_dict(b), "score": round(score, 4)}
            for b, score in result["items"]
        ],
    })