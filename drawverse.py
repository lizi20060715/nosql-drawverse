import streamlit as st
from pymongo import MongoClient
import redis, os, time, uuid, base64
from datetime import datetime

st.set_page_config(page_title="绘梦次元", page_icon="🎨", layout="centered")

hide_st_style = """
            <style>
            #MainMenu {visibility: hidden;}
            footer {visibility: hidden;}
            header {visibility: hidden;}
            .stForm {border: 1px solid #eee; border-radius: 12px; padding: 15px;}
            </style>
            """
st.markdown(hide_st_style, unsafe_allow_html=True)

if "user_id" not in st.session_state:
    st.session_state["user_id"] = str(uuid.uuid4())[:8]
if "role" not in st.session_state:
    st.session_state["role"] = "游客"
if "nickname" not in st.session_state:
    st.session_state["nickname"] = ""
if "avatar" not in st.session_state:
    st.session_state["avatar"] = ""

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

# ─────────────────────────────
# 顶部身份切换栏
# ─────────────────────────────
st.markdown("---")
col_role, col_nick, col_avatar = st.columns([2, 3, 2])

with col_role:
    role = st.radio("🎭 我的身份", ["游客", "雇主", "画师"], horizontal=True, key="role_radio")
    st.session_state["role"] = role

with col_nick:
    nickname = st.text_input("💬 昵称（别人看到的名字）", value=st.session_state.get("nickname",""), placeholder="起个酷点的名字吧~", key="nick_input")
    st.session_state["nickname"] = nickname

with col_avatar:
    st.markdown("**📸 上传头像**")
    avatar_file = st.file_uploader("选一张图", type=["png","jpg","jpeg"], key="avatar_upload")
    if avatar_file:
        b64 = base64.b64encode(avatar_file.read()).decode()
        st.session_state["avatar"] = f"data:image/{avatar_file.type.split('/')[1]};base64,{b64}"

role_emoji = {"游客":"👀", "雇主":"💼", "画师":"🎨"}[role]
st.info(f"{role_emoji} 你好，**{nickname or '神秘人'}**！用户ID: `{st.session_state['user_id']}`")
st.markdown("---")

# ─────────────────────────────
# 数据读写辅助函数
# ─────────────────────────────
def _now():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M")

def load_artists():
    if is_real_db:
        return list(db['artists'].find({}))
    return [
        {"_id":"A_demo1","name":"栗子","tags":["赛璐璐","日系","萌宠"],"portfolio":[{"likes":850},{"likes":620}],"user_id":"demo","nickname":"栗子"},
        {"_id":"A_demo2","name":"吉娃娃大王","tags":["厚涂","兽设"],"portfolio":[{"likes":1200}],"user_id":"demo","nickname":"吉娃娃大王"},
    ]

def load_commissions():
    if is_real_db:
        return list(db['commissions'].find({}).sort("budget", -1))
    return [
        {"_id":"C_demo1","employer_name":"萌宠爱好者","requirements":"想约一张我家吉娃娃的二次元拟人，要可爱的！","budget":800,"status":"open","applicants":[],"created_at":"2026-11-30"},
        {"_id":"C_demo2","employer_name":"匿名大佬","requirements":"约一张初音未来的插画，预算充足。","budget":1500,"status":"open","applicants":[],"created_at":"2026-12-01"},
    ]

def bump_hot(name, delta=1):
    if is_real_db:
        r.zincrby('drawverse_rank', delta, name)

# ─────────────────────────────
# Tab1 画师监测 + 入驻表单
# ─────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs(["🎨 画师监测", "📝 约稿大厅", "🏆 热度榜单", "👤 我的工作台"])

with tab1:
    st.markdown("#### 🖼️ 全部画师")
    
    artists = load_artists()
    if not artists:
        st.info("还没有画师入驻哦，快成为第一个吧！")
    
    for artist in artists:
        likes = sum(p.get('likes', 0) for p in artist.get('portfolio', []))
        base_line = likes * 0.8
        tags_html = " / ".join(artist.get('tags', [])) or "暂无标签"
        
        with st.container():
            col_ava, col_info, col_like = st.columns([1, 3, 1])
            with col_ava:
                st.markdown(f"### 🎨")
            with col_info:
                st.markdown(f"**{artist.get('name','未知')}** · {artist.get('nickname','')}")
                st.caption(f"标签: {tags_html}")
                st.caption(f"基线 {base_line:.0f} · 当前状态：接单中")
            with col_like:
                st.markdown(f"### 👍 {likes}")
                if st.button("点赞 +1", key=f"like_{artist.get('_id','')}"):
                    if is_real_db:
                        db['artists'].update_one({"_id": artist["_id"]}, {"$inc": {"portfolio.0.likes": 1}})
                    bump_hot(artist.get('name',''), 1)
                    st.success("💗 点赞成功！热度榜实时更新啦")
                    st.rerun()
        st.divider()
    
    if role == "画师":
        st.markdown("---")
        st.markdown("#### 🪪 我要入驻")
        with st.form("join_artist"):
            j_name = st.text_input("画师艺名 *", value=nickname, placeholder="画圈里用的名字")
            j_tags = st.multiselect("擅长风格 *", ["赛璐璐","厚涂","日系","古风","同人","兽设","Q版","萌宠","写实","Vocaloid"], default=["赛璐璐"])
            j_intro = st.text_area("自我介绍", placeholder="你擅长什么画风？接稿偏好？")
            j_portfolio = st.file_uploader("上传代表作品（可选，可多选）", type=["png","jpg","jpeg"], accept_multiple_files=True, key="join_portfolio")
            
            if st.form_submit_button("🎨 正式入驻"):
                if not j_name or not j_tags:
                    st.error("艺名和风格必填哦~")
                else:
                    portfolio_data = []
                    for f in (j_portfolio or []):
                        b64 = base64.b64encode(f.read()).decode()
                        portfolio_data.append({
                            "work_id": str(uuid.uuid4())[:6],
                            "name": f.name,
                            "likes": 0,
                            "image": f"data:image/{f.type.split('/')[1]};base64,{b64[:200]}..."
                        })
                    if not portfolio_data:
                        portfolio_data = [{"work_id": str(uuid.uuid4())[:6], "name": "代表作品1", "likes": 0}]
                    
                    if is_real_db:
                        db['artists'].insert_one({
                            "_id": "A_" + st.session_state["user_id"],
                            "name": j_name,
                            "nickname": nickname,
                            "user_id": st.session_state["user_id"],
                            "tags": j_tags,
                            "intro": j_intro,
                            "portfolio": portfolio_data,
                            "joined_at": _now(),
                        })
                    bump_hot(j_name, 10)
                    st.success(f"🎉 欢迎 {j_name} 入驻绘梦次元！快去约稿大厅接单吧~")
                    st.rerun()

# ─────────────────────────────
# Tab2 约稿大厅 + 发布征集 + 接单
# ─────────────────────────────
with tab2:
    st.markdown("#### 📋 全部约稿征集")
    
    orders = load_commissions()
    if not orders:
        st.info("暂时还没有征集，成为雇主发一个吧！")
    
    for order in orders:
        status_badge = {"open":"🟢 招募中","closed":"🔴 已关闭","in_progress":"🟡 进行中"}.get(order.get("status","open"),"🟢 招募中")
        applicants = order.get("applicants", []) or []
        
        with st.container():
            col_main, col_budget = st.columns([3, 1])
            with col_main:
                st.markdown(f"### {status_badge} ¥ {order.get('budget',0)}")
                st.caption(f"雇主：{order.get('employer_name','匿名')} · 发布于 {order.get('created_at','-')}")
                st.write(order.get("requirements","无特殊要求"))
                if applicants:
                    st.caption(f"已有 {len(applicants)} 位画师申请：{', '.join([a.get('artist_name','') for a in applicants])}")
            with col_budget:
                if role == "画师":
                    if not is_real_db:
                        st.button("✋ 我要接单 (演示)", disabled=True)
                    elif st.button("✋ 我要接单", key=f"apply_{order.get('_id','')}"):
                        if not nickname:
                            st.error("请先填昵称哦~")
                        else:
                            existing = [a for a in applicants if a.get("user_id") == st.session_state["user_id"]]
                            if existing:
                                st.warning("你已经申请过啦，耐心等雇主回复~")
                            else:
                                db['commissions'].update_one(
                                    {"_id": order["_id"]},
                                    {"$addToSet": {"applicants": {
                                        "user_id": st.session_state["user_id"],
                                        "artist_name": nickname,
                                        "applied_at": _now(),
                                    }}}
                                )
                                bump_hot(nickname, 5)
                                st.success("🎉 申请成功！雇主会看到你的~")
                                st.rerun()
                elif role == "游客":
                    st.caption("👀 游客浏览中")
        st.divider()
    
    if role == "雇主":
        st.markdown("---")
        st.markdown("#### 📣 发布新征集")
        with st.form("post_commission"):
            c_title = st.text_input("征集标题 *", placeholder="例：约一张我家猫的Q版头像")
            c_budget = st.number_input("预算（元）*", min_value=50, max_value=50000, value=500, step=100)
            c_req = st.text_area("详细要求 *", placeholder="画风、尺寸、用途、截止日期...")
            c_tags = st.multiselect("偏好风格", ["赛璐璐","厚涂","日系","古风","Q版","写实","其他"])
            c_contact = st.text_input("联系方式（可选）", placeholder="微信号 / QQ / 邮箱")
            
            if st.form_submit_button("🚀 立即发布"):
                if not c_title or not c_req or c_budget < 50:
                    st.error("标题、预算、详细要求都必填哦~")
                else:
                    order_id = "C_" + st.session_state["user_id"] + "_" + str(int(time.time()))
                    if is_real_db:
                        db['commissions'].insert_one({
                            "_id": order_id,
                            "employer_name": nickname or "匿名雇主",
                            "employer_id": st.session_state["user_id"],
                            "title": c_title,
                            "requirements": c_req,
                            "budget": c_budget,
                            "tags": c_tags,
                            "contact": c_contact,
                            "status": "open",
                            "applicants": [],
                            "created_at": _now(),
                        })
                    st.success(f"✅ 发布成功！ID: {order_id}，画师们马上就能看到啦~")
                    st.rerun()

# ─────────────────────────────
# Tab3 热度榜单
# ─────────────────────────────
with tab3:
    st.markdown("#### 🏆 画师热度实时榜")
    st.caption("数据来自 Redis Sorted Set，有人点赞/申请/入驻自动加分")
    
    refresh_col1, refresh_col2 = st.columns([3, 1])
    with refresh_col2:
        if st.button("🔄 刷新榜单"):
            st.rerun()
    
    if is_real_db:
        try:
            top = r.zrevrange('drawverse_rank', 0, -1, withscores=True)
            r.zcard('drawverse_rank')
        except Exception:
            top = []
    else:
        top = [("吉娃娃大王", 120), ("栗子", 85), ("小鱼", 45), ("其他画师", 30)]
    
    if not top:
        st.info("暂无数据，快去点赞画师吧~")
    else:
        max_score = max(int(s) for _, s in top)
        for i, (name, score) in enumerate(top):
            score = int(score)
            medal = ["🥇","🥈","🥉"][i] if i < 3 else f"#{i+1}"
            bar_pct = int(score / max_score * 100)
            bar_color = ["#FFD700","#C0C0C0","#CD7F32"] + ["#FFB6C1"] * (len(top)-3)
            c = bar_color[i]
            
            st.markdown(f"""
            <div style="margin-bottom:12px;">
                <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                    <span style="font-size:18px;font-weight:bold;">{medal} {name}</span>
                    <span style="color:{c};font-weight:bold;">🔥 {score}</span>
                </div>
                <div style="background:#f0f0f0;border-radius:8px;height:12px;overflow:hidden;">
                    <div style="background:linear-gradient(90deg,{c},{c}99);width:{bar_pct}%;height:100%;border-radius:8px;"></div>
                </div>
            </div>
            """, unsafe_allow_html=True)
    
    st.markdown("---")
    st.markdown("#### 💡 热度规则")
    st.caption("👍 被点赞 +1  |  ✋ 被申请接单 +5  |  🎨 入驻 +10")

# ─────────────────────────────
# Tab4 我的工作台
# ─────────────────────────────
with tab4:
    st.markdown("#### 👤 我的工作台")
    
    if role == "游客":
        st.info("👀 游客模式：切换身份才能发布征集/接单哦~")
    
    elif role == "雇主":
        st.markdown("##### 📣 我发布的征集")
        if is_real_db:
            my_orders = list(db['commissions'].find({"employer_id": st.session_state["user_id"]}).sort("created_at", -1))
        else:
            my_orders = []
        
        if not my_orders:
            st.info("还没发布过征集~ 去约稿大厅发一个吧！")
        for o in my_orders:
            status = {"open":"🟢 招募中","closed":"🔴 已关闭","in_progress":"🟡 进行中"}.get(o.get("status","open"),"🟢")
            with st.expander(f"{status} ¥{o.get('budget')} - {o.get('title','未命名')}"):
                st.write(f"**要求**: {o.get('requirements')}")
                st.write(f"**风格**: {', '.join(o.get('tags',[]))}")
                st.write(f"**发布于**: {o.get('created_at')}")
                applicants = o.get("applicants", []) or []
                st.markdown(f"##### ✍️ 申请的画师 ({len(applicants)}人)")
                if not applicants:
                    st.caption("暂时还没画师申请~")
                for a in applicants:
                    st.markdown(f"- 🎨 **{a.get('artist_name','匿名')}** · {a.get('applied_at','-')}")
                if o.get("status") == "open" and is_real_db:
                    new_status = "🔒 关闭征集" if st.button("🔒 关闭这条", key=f"close_{o['_id']}") else None
                    if new_status:
                        db['commissions'].update_one({"_id": o["_id"]}, {"$set": {"status": "closed"}})
                        st.rerun()
    
    elif role == "画师":
        st.markdown("##### 🎨 我上传的作品")
        if is_real_db:
            me = db['artists'].find_one({"user_id": st.session_state["user_id"]})
        else:
            me = None
        
        if not me:
            st.info("还没入驻哦~ 去 Tab1 「我要入驻」吧！")
        else:
            st.success(f"✅ 已是入驻画师：**{me.get('name')}** · 入驻于 {me.get('joined_at')}")
            likes = sum(p.get('likes',0) for p in me.get('portfolio',[]))
            st.markdown(f"**总点赞: 👍 {likes}** · **标签: {' / '.join(me.get('tags',[]))}**")
            
            st.markdown("##### ✋ 我申请的约稿")
            if is_real_db:
                applied = list(db['commissions'].find({"applicants.user_id": st.session_state["user_id"]}))
            else:
                applied = []
            if not applied:
                st.caption("还没申请过约稿~")
            for a in applied:
                st.markdown(f"- 📋 ¥{a.get('budget')} **{a.get('title','未命名')}** · {a.get('employer_name','')}")

    st.markdown("---")
    st.markdown("#### 💾 我的Session信息")
    st.code(f"user_id: {st.session_state['user_id']}\nrole: {st.session_state['role']}\nnickname: {st.session_state.get('nickname','')}\navatar: {'有' if st.session_state.get('avatar') else '无'}\n数据库: {'云端' if is_real_db else '演示'}")

# ─────────────────────────────
# 底部统计
# ─────────────────────────────
st.markdown("---")
c1, c2, c3 = st.columns(3)
artists = load_artists()
orders = load_commissions()
c1.metric("🎨 画师", len(artists))
c2.metric("📋 约稿", len(orders))
open_orders = len([o for o in orders if o.get("status","open")=="open"])
c3.metric("🟢 招募中", open_orders)
