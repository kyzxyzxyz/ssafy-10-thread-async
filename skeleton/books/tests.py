import os
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Book, Category, Comment, Thread

User = get_user_model()


@mock.patch.dict(os.environ, {"GMS_KEY": ""})  # 테스트는 오프라인(TF-IDF) 으로 동작
class BooksAsyncTests(TestCase):
    fixtures = ["categories.json", "books.json"]

    def setUp(self):
        self.alice = User.objects.create_user("alice", password="pw-test-1234")
        self.bob = User.objects.create_user("bob", password="pw-test-1234")
        self.book = Book.objects.first()
        self.thread = Thread.objects.create(
            title="t", content="c", book=self.book, user=self.alice
        )

    # F1004
    def test_index_and_filter(self):
        res = self.client.get(reverse("books:index"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.context["books"]), Book.objects.count())

        category = Category.objects.get(name="경제/경영")
        res = self.client.get(reverse("books:filter_category"), {"category": category.name})
        data = res.json()
        self.assertEqual(len(data["books"]), category.books.count())
        self.assertTrue(all(b["category"] == category.name for b in data["books"]))

        res = self.client.get(reverse("books:filter_category"), {"category": ""})
        self.assertEqual(len(res.json()["books"]), Book.objects.count())

    # F1002
    def test_likes_toggle(self):
        url = reverse("books:likes", args=[self.book.pk, self.thread.pk])
        self.assertEqual(self.client.post(url).status_code, 401)

        self.client.force_login(self.bob)
        data = self.client.post(url).json()
        self.assertEqual(data, {"is_liked": True, "likes_count": 1})
        data = self.client.post(url).json()
        self.assertEqual(data, {"is_liked": False, "likes_count": 0})

    # F1003
    def test_comment_create_delete(self):
        create_url = reverse("books:create_comment", args=[self.book.pk, self.thread.pk])
        self.assertEqual(self.client.post(create_url, {"content": "x"}).status_code, 401)

        self.client.force_login(self.bob)
        res = self.client.post(create_url, {"content": "hello"})
        self.assertEqual(res.status_code, 201)
        comment_id = res.json()["id"]
        self.assertEqual(res.json()["username"], "bob")

        delete_url = reverse("books:delete_comment", args=[self.book.pk, comment_id])
        # 다른 사용자는 삭제 불가
        self.client.force_login(self.alice)
        self.assertEqual(self.client.post(delete_url).status_code, 403)
        self.assertTrue(Comment.objects.filter(pk=comment_id).exists())

        self.client.force_login(self.bob)
        self.assertEqual(self.client.post(delete_url).status_code, 200)
        self.assertFalse(Comment.objects.filter(pk=comment_id).exists())

    # F1001
    def test_follow(self):
        url = reverse("accounts:follow", args=[self.alice.pk])
        self.assertEqual(self.client.post(url).status_code, 401)

        self.client.force_login(self.bob)
        data = self.client.post(url).json()
        self.assertEqual(data["is_followed"], True)
        self.assertEqual(data["followers_count"], 1)
        data = self.client.post(url).json()
        self.assertEqual(data["is_followed"], False)

        # 자기 자신 팔로우 불가
        self.client.force_login(self.alice)
        self.assertEqual(self.client.post(url).status_code, 400)

    # F1005
    def test_recommend(self):
        res = self.client.get(reverse("books:recommend", args=[self.book.pk]))
        data = res.json()
        self.assertEqual(data["method"], "tfidf")
        self.assertEqual(len(data["books"]), 6)
        self.assertNotIn(self.book.pk, [b["id"] for b in data["books"]])

        self.client.force_login(self.alice)
        data = self.client.get(reverse("books:recommend_user")).json()
        self.assertEqual(data["basis"], "activity")
        self.assertNotIn(self.book.pk, [b["id"] for b in data["books"]])
