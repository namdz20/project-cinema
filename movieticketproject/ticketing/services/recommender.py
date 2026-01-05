
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from ..models import Movie, Review

"""Lưu model gợi ý nội dung trong RAM

Tránh build lại mỗi request → tối ưu hiệu năng"""
tfidf_matrix = None
cosine_sim = None
movie_indices = None
"""HỆ THỐNG GỢI Ý PHIM DẠNG HYBRID, gồm 2 hướng:

1️ Content-based filtering
→ Gợi ý phim dựa trên nội dung phim (title, mô tả, đạo diễn, diễn viên, thể loại)

2️  Collaborative filtering
→ Gợi ý phim dựa trên hành vi người dùng khác (review + rating)

3️  Hybrid
→ Nếu có dữ liệu user → dùng collaborative
→ Nếu không → fallback sang content-based"""
def build_content_model():#Đây là hàm khởi tạo AI gợi ý phim
    global tfidf_matrix, cosine_sim, movie_indices
    movies = Movie.objects.all().prefetch_related("genres")#Lấy toàn bộ phim + thể loại từ database
    if not movies:
        return
    data = []
    for m in movies:
        genres = " ".join([g.name for g in m.genres.all()])
        ##Ghép nội dung phim thành 1 chuỗi text Mỗi bộ phim được biểu diễn bằng một văn bản gồm tên phim, mô tả, đạo diễn, diễn viên và thể loại.
        text = f"{m.title} {m.description or ''} {m.director or ''} {m.cast or ''} {genres}"
        data.append({"id": m.id, "content": text})
    df = pd.DataFrame(data)#Chuyển thành DataFrame
    #Chuyển văn bản → vector số
    tfidf = TfidfVectorizer(stop_words="english")
    tfidf_matrix = tfidf.fit_transform(df["content"])
    """
    Từ nào quan trọng → trọng số cao
    Từ chung chung → trọng số thấp
    """
    cosine_sim = cosine_similarity(tfidf_matrix, tfidf_matrix)#Tính độ giống nhau giữa các phim
    movie_indices = pd.Series(df.index, index=df["id"])#tạo bảng index phim giúp truy nhanh phim trong ma trận similarity

def get_similar_movies_content(movie_id, top_n=5):#GỢI Ý PHIM THEO NỘI DUNG dùng khi user chưa đăng nhập hoặc chưa có dữ liệu review
    global tfidf_matrix, cosine_sim, movie_indices
    if cosine_sim is None:#Build model nếu chưa có
        build_content_model()
    if movie_id not in movie_indices.index:
        return []
    idx = movie_indices[movie_id]#Lấy index phim hiện tại
    sim_scores = list(enumerate(cosine_sim[idx]))#So phim hiện tại với tất cả phim khác
    sim_scores = sorted(sim_scores, key=lambda x: x[1], reverse=True)#Sắp xếp theo độ giống
    sim_scores = sim_scores[1: top_n+1]#lấy top phim
    similar_indices = [i[0] for i in sim_scores]
    movie_ids = movie_indices.index[similar_indices].tolist()
    return Movie.objects.filter(id__in=movie_ids)#Trả về Movie queryset

def get_similar_movies_collaborative(user, top_n=5):#GỢI Ý DỰA TRÊN hành vi NGƯỜI DÙNG
    reviews = Review.objects.all()#Lấy toàn bộ review
    if not reviews.exists():
        return []

    # Chuẩn bị data
    data = []
    for r in reviews:
        data.append((r.user.id, r.movie.id, r.rating))
    df = pd.DataFrame(data, columns=["userId", "movieId", "rating"])#Tạo DataFrame user–movie–rating

    # Tạo User-Item Matrix
    user_item_matrix = df.pivot_table(index="userId", columns="movieId", values="rating").fillna(0)

    # Nếu user chưa có dữ liệu -> return []
    if user.id not in user_item_matrix.index:
        return []

    # Cosine similarity giữa users
    user_sim = cosine_similarity(user_item_matrix)
    user_sim_df = pd.DataFrame(user_sim, index=user_item_matrix.index, columns=user_item_matrix.index)

    # Tìm user tương tự nhất
    similar_users = user_sim_df[user.id].sort_values(ascending=False).drop(user.id).head(3).index

    # Lấy phim mà user tương tự đã đánh giá cao (rating >= 4)
    candidate_movies = df[(df["userId"].isin(similar_users)) & (df["rating"] >= 4)]["movieId"].unique()

    # Loại bỏ phim mà user đã xem
    watched = df[df["userId"] == user.id]["movieId"].unique()
    recommended = set(candidate_movies) - set(watched)

    return Movie.objects.filter(id__in=list(recommended))[:top_n]

# ================== Hệ thống Hybrid ==================
def get_recommendations(user=None, movie=None, top_n=5):
    """Hệ thống ưu tiên gợi ý dựa trên hành vi người dùng.
Nếu không có dữ liệu, hệ thống sẽ fallback sang gợi ý dựa trên nội dung phim"""
    if user and Review.objects.filter(user=user).exists():
        movies = get_similar_movies_collaborative(user, top_n)
        if movies:
            return movies
    if movie:
        return get_similar_movies_content(movie.id, top_n)
    return Movie.objects.none()
