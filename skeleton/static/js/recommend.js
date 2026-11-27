// F1005 추천 도서 비동기 렌더링 공용 스크립트
function renderRecommendations(container, url) {
  const escapeHtml = (str) => String(str).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ))
  const methodLabel = { embedding: 'AI 임베딩 유사도', tfidf: 'TF-IDF 텍스트 유사도' }

  container.innerHTML = '<div class="text-muted">추천 도서를 불러오는 중...</div>'
  axios.get(url)
    .then((response) => {
      const { books, method, basis } = response.data
      const bySimilarity = !basis || basis === 'activity'
      const basisLabel = { genre: '관심 장르 평점순', popular: '인기 도서' }
      const label = document.querySelector(`[data-method-for="${container.id}"]`)
      if (label) label.textContent = bySimilarity ? `(${methodLabel[method] || method} 기반)` : `(${basisLabel[basis]})`

      if (!books.length) {
        container.innerHTML = '<div class="text-muted">추천할 도서가 없습니다.</div>'
        return
      }
      container.innerHTML = books.map((book) => `
        <div class="col">
          <a href="/books/${book.id}/" class="card h-100 text-decoration-none rec-card">
            <img src="${escapeHtml(book.cover)}" class="card-img-top" alt="${escapeHtml(book.title)}">
            <div class="card-body p-2">
              <div class="small fw-semibold text-dark">${escapeHtml(book.title)}</div>
              <div class="small text-muted">${escapeHtml(book.author)}</div>
              <span class="badge text-bg-light">${escapeHtml(book.category)}</span>
              <span class="badge text-bg-success">${bySimilarity ? `유사도 ${(book.score * 100).toFixed(1)}%` : `평점 ${(book.score * 10).toFixed(1)}`}</span>
            </div>
          </a>
        </div>
      `).join('')
    })
    .catch((error) => {
      console.error(error)
      container.innerHTML = '<div class="text-danger">추천 도서를 불러오지 못했습니다.</div>'
    })
}
