import streamlit as st
from pymongo import MongoClient
import redis
import os

st.set_page_config(page_title="绘梦次元", page_icon="🎨", layout="centered")

hide_st_style = """
            <style>
            #MainMenu {visibility: hidden;}
            footer {visibility: hidden;}
            header {visibility: hidden;}
            </style>
            """
st.markdown(hide_st_style, unsafe_allow_html=True)

@st.cache_resource
def get_db():
    mongo_uri = None
    redis_url = None
    err_msg = ""

    try:
        mongo_uri = st.secrets.get("MONGO_URI") or os.environ.get("MONGO_URI") or os.environ.get("MONGO_PUBLIC_URL")
        redis_url = st.secrets.get("REDIS_URL") or os.environ.get("REDIS_URL") or os.environ.get("REDIS_PUBLIC_URL")
    except Exception:
        mongo_uri = os.environ.get("MONGO_URI") or os.environ.get("MONGO_PUBLIC_URL")
        redis_url = os.environ.get("REDIS_URL") or os.environ.get("REDIS_PUBLIC_URL")

    if not mongo_uri:
        mongo_uri = "mongodb://localhost:27017/"

    st.session_state["_db_info"] = {
        "mongo_set": bool(mongo_uri and "localhost" not in mongo_uri),
        "redis_set": bool(redis_url),
        "mongo_host": mongo_uri.split("@")[-1].split("/")[0] if "@" in mongo_uri else "default",
    }

    try:
        client = MongoClient(mongo_uri, serverSelectionTimeoutMS=8000)
        client.server_info()
        db = client['AnimeArtPlatform']

        if redis_url:
            r = redis.from_url(redis_url, decode_responses=True, protocol=2, socket_connect_timeout=8)
        else:
            r = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True, protocol=2)
        r.ping()

        return db, r, True, ""
    except Exception as e:
        err_msg = str(e)
        return None, None, False, err_msg

db, r, is_real_db, err_msg = get_db()

st.markdown("""
    <div style="display: flex; align-items: center; margin-bottom: 20px; padding-top: 20px;">
        <div style="background-color: #FF69B4; color: white; padding: 10px 15px; border-radius: 10px; font-weight: bold; font-size: 24px; margin-right: 15px;">
            绘梦
        </div>
        <div>
            <h2 style="margin: 0; padding: 0; color: #333;">绘梦次元工作台</h2>
            <p style="margin: 0; color: gray; font-size: 14px;">数据来自 MongoDB & Redis 实时同步</p>
        </div>
    </div>
    """, unsafe_allow_html=True)

if is_real_db:
    st.success("✅ 云端数据库已连接 · 数据实时同步中")
else:
    st.warning("⚠️ 演示模式：当前展示预设数据")
    if err_msg:
        with st.expander("🔍 连接诊断信息（开发者看）"):
            st.code(err_msg[:500])
            info = st.session_state.get("_db_info", {})
            st.write(f"MongoDB 已配置: {info.get('mongo_set')}")
            st.write(f"Redis 已配置: {info.get('redis_set')}")
            st.write(f"MongoDB 主机: {info.get('mongo_host')}")

tab1, tab2, tab3 = st.tabs(["🎨 画师监测", "📝 约稿大厅", "🏆 热度榜单"])

with tab1:
    st.markdown("#### 画师状态看板")
    
    if is_real_db:
        artists = list(db['artists'].find({}))
    else:
        artists = [
            {"name": "栗子", "tags": ["赛璐璐", "日系", "萌宠"], "portfolio": [{"likes": 850}, {"likes": 620}]},
            {"name": "吉娃娃大王", "tags": ["厚涂", "兽设"], "portfolio": [{"likes": 1200}]}
        ]

    for artist in artists:
        likes = sum(p.get('likes', 0) for p in artist.get('portfolio', []))
        base_line = likes * 0.8 
        
        st.markdown(f"""
        <div style="border-left: 6px solid #f5a623; background-color: #fcfcfc; padding: 20px; border-radius: 8px; margin-bottom: 15px; box-shadow: 0 2px 4px rgba(0,0,0,0.05);">
            <p style="margin: 0; color: #666; font-size: 16px;">画师：{artist.get('name', '未知')}</p>
            <h1 style="margin: 5px 0; color: #f5a623; font-size: 36px;">{likes} <span style="font-size: 20px;">赞</span></h1>
            <p style="margin: 0; color: #999; font-size: 14px;">基线 {base_line:.0f} · 当前状态：接单中</p>
            <p style="margin: 0; color: #999; font-size: 14px;">标签：{' / '.join(artist.get('tags', []))}</p>
        </div>
        """, unsafe_allow_html=True)

with tab2:
    st.markdown("#### 最新约稿需求")
    
    if is_real_db:
        orders = list(db['commissions'].find({}).sort("budget", -1))
    else:
        orders = [
            {"employer_name": "萌宠爱好者", "requirements": "想约一张我家吉娃娃的二次元拟人，要可爱的！", "budget": 800},
            {"employer_name": "匿名大佬", "requirements": "约一张初音未来的插画，预算充足。", "budget": 1500}
        ]
        
    for order in orders:
        st.markdown(f"""
        <div style="border-left: 6px solid #2b5cff; background-color: #fcfcfc; padding: 20px; border-radius: 8px; margin-bottom: 15px; box-shadow: 0 2px 4px rgba(0,0,0,0.05);">
            <p style="margin: 0; color: #666; font-size: 16px;">雇主：{order.get('employer_name', '匿名')}</p>
            <h3 style="margin: 5px 0; color: #2b5cff;">¥ {order.get('budget', 0)}</h3>
            <p style="margin: 0; color: #999; font-size: 14px;">要求：{order.get('requirements', '无')}</p>
        </div>
        """, unsafe_allow_html=True)

with tab3:
    st.markdown("#### 画师热度排行榜")
    
    if is_real_db:
        r.zadd('drawverse_rank', {'吉娃娃大王': 120, '栗子': 85, '其他画师': 30})
        top_artists = r.zrevrange('drawverse_rank', 0, -1, withscores=True)
    else:
        top_artists = [('吉娃娃大王', 120), ('栗子', 85), ('其他画师', 30)]
        
    for i, (name, score) in enumerate(top_artists):
        medal = ["🥇", "🥈", "🥉"][i] if i < 3 else "🏅"
        st.markdown(f"### {medal} {name} —— 热度值: **{int(score)}**")
