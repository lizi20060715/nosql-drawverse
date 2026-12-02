import streamlit as st
from pymongo import MongoClient
import redis, os, time, uuid, base64, json, hashlib, secrets
from datetime import datetime

st.set_page_config(page_title="绘梦次元", page_icon="🎨", layout="wide")

# ── 默认兔子头像（SVG base64） ──
_DEFAULT_SVG = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 200 200'>
<rect width='200' height='200' fill='#FFF0F5' rx='100'/>
<ellipse cx='70' cy='55' rx='18' ry='45' fill='#FFB6C1'/>
<ellipse cx='130' cy='55' rx='18' ry='45' fill='#FFB6C1'/>
<ellipse cx='70' cy='60' rx='8' ry='30' fill='#FF9999'/>
<ellipse cx='130' cy='60' rx='8' ry='30' fill='#FF9999'/>
<circle cx='100' cy='120' r='55' fill='#FFFAFA'/>
<ellipse cx='100' cy='135' rx='25' ry='18' fill='#FFE4E1'/>
<circle cx='82' cy='115' r='7' fill='#333'/>
<circle cx='118' cy='115' r='7' fill='#333'/>
<circle cx='84' cy='113' r='2.5' fill='white'/>
<circle cx='120' cy='113' r='2.5' fill='white'/>
<ellipse cx='100' cy='132' rx='4' ry='3' fill='#FFB6C1'/>
<path d='M94 140 Q100 146 106 140' stroke='#FF9999' fill='none' stroke-width='2' stroke-linecap='round'/>
<circle cx='68' cy='130' r='6' fill='#FFB6C1' opacity='0.6'/>
<circle cx='132' cy='130' r='6' fill='#FFB6C1' opacity='0.6'/>
</svg>"""
DEFAULT_AVATAR = "data:image/svg+xml;base64," + base64.b64encode(_DEFAULT_SVG.encode()).decode()

hide_st = """
<style>
#MainMenu {visibility:hidden;} footer {visibility:hidden;} header {visibility:hidden;}
.chat-bubble {padding:10px 14px;border-radius:14px;margin:4px 0;max-width:80%;font-size:14px;}
.chat-me {background:#FF69B4;color:white;margin-left:auto;}
.chat-other {background:#f0f0f0;color:#333;}
.role-chip {display:inline-block;padding:2px 10px;border-radius:10px;font-size:12px;margin-right:4px;}
.biz-chip {background:#FFE4F1;color:#FF69B4;padding:3px 10px;border-radius:12px;font-size:12px;margin:3px;display:inline-block;}
</style>
"""
st.markdown(hide_st, unsafe_allow_html=True)

# ── Session ──
if "logged_in" not in st.session_state: st.session_state["logged_in"] = False
if "me" not in st.session_state: st.session_state["me"] = None
if "view_artist_id" not in st.session_state: st.session_state["view_artist_id"] = None
if "view_commission_id" not in st.session_state: st.session_state["view_commission_id"] = None

# ── DB ──
@st.cache_resource
def get_db():
    mongo_uri = redis_url = None
    try:
        mongo_uri = st.secrets.get("MONGO_URI") or os.environ.get("MONGO_URI") or os.environ.get("MONGO_PUBLIC_URL")
        redis_url = st.secrets.get("REDIS_URL") or os.environ.get("REDIS_URL") or os.environ.get("REDIS_PUBLIC_URL")
    except:
        mongo_uri = os.environ.get("MONGO_URI") or os.environ.get("MONGO_PUBLIC_URL")
        redis_url = os.environ.get("REDIS_URL") or os.environ.get("REDIS_PUBLIC_URL")
    if not mongo_uri: mongo_uri = "mongodb://localhost:27017/"
    try:
        c = MongoClient(mongo_uri, serverSelectionTimeoutMS=8000); c.server_info()
        db = c['AnimeArtPlatform']
        if redis_url: r = redis.from_url(redis_url, decode_responses=True, protocol=2, socket_connect_timeout=8)
        else: r = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True, protocol=2)
        r.ping()
        return db, r, True, ""
    except Exception as e:
        return None, None, False, str(e)

db, r, is_real_db, err_msg = get_db()

# ── 密码工具 ──
def hash_pw(pw, salt=None):
    if salt is None: salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), 100000).hex()
    return salt, h

def verify_pw(pw, salt, h):
    _, test = hash_pw(pw, salt)
    return test == h

# ── 文件工具（带 Pillow 压缩，防止 base64 过大） ──
from PIL import Image
import io

def compress_image(f, max_size=800, quality=85):
    if f is None: return ""
    img = Image.open(f)
    if img.mode in ('RGBA','P'):
        img = img.convert('RGB')
    w, h = img.size
    if max(w, h) > max_size:
        ratio = max_size / max(w, h)
        img = img.resize((int(w*ratio), int(h*ratio)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=quality, optimize=True)
    buf.seek(0)
    b64 = base64.b64encode(buf.read()).decode()
    return f"data:image/jpeg;base64,{b64}"

def file_to_b64(f):
    if f is None: return ""
    try: return compress_image(f)
    except:
        b64 = base64.b64encode(f.read()).decode()
        return f"data:{f.type};base64,{b64}"

def now(): return datetime.utcnow().strftime("%m-%d %H:%M")

# ── Chat ──
def chat_key(): return "drawverse_chat"
def send_msg(text):
    if not text.strip(): return
    me = st.session_state["me"]
    msg = {"uid": me["user_id"], "name": me.get("nickname","匿名"),
           "role": me.get("role",""), "text": text.strip(), "t": now()}
    if is_real_db:
        r.lpush(chat_key(), json.dumps(msg, ensure_ascii=False))
        r.ltrim(chat_key(), 0, 199)
def get_msgs():
    if is_real_db:
        raw = r.lrange(chat_key(), 0, 99)
        return [json.loads(x) for x in reversed(raw)]
    return [{"uid":"sys","name":"系统","role":"","text":"欢迎~ 注册登录后就能发帖了","t":now()}]

def bump_hot(name, d=1):
    if is_real_db and name: r.zincrby('drawverse_rank', d, name)

# ── 留言板 ──
def add_message(target_type, target_id, text):
    text = (text or "").strip()
    if not text: return
    me = st.session_state.get("me") or {}
    msg = {
        "target_type": target_type, "target_id": target_id,
        "from_user_id": me.get("user_id", "anon"),
        "from_nickname": me.get("nickname", "匿名"),
        "from_role": me.get("role", ""),
        "from_avatar": me.get("avatar") or DEFAULT_AVATAR,
        "text": text, "created_at": now(),
    }
    if is_real_db:
        db['messages'].insert_one(msg)

def get_messages(target_type, target_id, limit=50):
    if is_real_db:
        return list(db['messages'].find({"target_type": target_type, "target_id": target_id}).sort("created_at", -1).limit(limit))
    return []

def render_messages(target_type, target_id):
    msgs = get_messages(target_type, target_id)
    if not msgs:
        st.caption("💭 还没有留言，快来抢沙发~")
    else:
        for m in msgs:
            left, right = st.columns([1, 11])
            with left:
                av = m.get("from_avatar") or DEFAULT_AVATAR
                st.markdown(f'<img src="{av}" width="36" style="border-radius:50%;border:1px solid #FFB6C1;">', unsafe_allow_html=True)
            with right:
                rc = {"画师":"#FF69B4","雇主":"#2b5cff","游客":"#888"}.get(m.get("from_role",""),"#888")
                st.markdown(f"**{m.get('from_nickname','')}** <span class='role-chip' style='background:{rc};color:white;font-size:10px;'>{m.get('from_role','')}</span> <span style='color:gray;font-size:11px;'>{m.get('created_at','')}</span>", unsafe_allow_html=True)
                st.markdown(f"<div style='background:#fafafa;padding:6px 10px;border-radius:8px;margin:2px 0;'>{m.get('text','')}</div>", unsafe_allow_html=True)
    
    with st.form(f"msg_{target_type}_{target_id}", clear_on_submit=True):
        mc1, mc2 = st.columns([5, 1])
        with mc1: mt = st.text_input("💬 写个留言吧...", label_visibility="collapsed", key=f"mt_{target_type}_{target_id}")
        with mc2:
            if st.form_submit_button("📤"):
                add_message(target_type, target_id, mt); st.rerun()

# ══════════════ LOGIN / REGISTER ══════════════
st.markdown("""
<div style="display:flex;align-items:center;margin-bottom:15px;padding-top:10px;">
    <div style="background:#FF69B4;color:white;padding:10px 15px;border-radius:10px;font-weight:bold;font-size:24px;margin-right:15px;">绘梦</div>
    <div><h2 style="margin:0;">绘梦次元 · 二次元画师约稿平台</h2>
    <p style="margin:0;color:gray;font-size:13px;">MongoDB + Redis 双存储 · 永久在线 · 支持互动</p></div>
</div>
""", unsafe_allow_html=True)

if not st.session_state["logged_in"]:
    st.markdown("---")
    status_col, chat_col = st.columns([3, 1])
    with status_col:
        if is_real_db: st.success("✅ 云端数据库已连接")
        else: st.warning("⚠️ 演示模式")
    with chat_col: st.metric("💬 在线消息", int(r.llen(chat_key()) or 0) if is_real_db else 0)
    st.markdown("---")
    
    st.markdown("## 🔐 欢迎来到绘梦次元")
    st.caption("注册/登录后就能发布约稿、接单、上传作品、和朋友聊天啦~")
    
    tab_l, tab_r = st.tabs(["🔑 登录", "📝 注册"])
    
    with tab_l:
        with st.form("login"):
            u = st.text_input("用户名")
            p = st.text_input("密码", type="password")
            if st.form_submit_button("🚀 登录"):
                if not u or not p: st.error("用户名和密码必填"); st.stop()
                if is_real_db:
                    user = db['users'].find_one({"username": u})
                else:
                    demo = {"username":"栗子","password":"123456","nickname":"栗子","role":"画师"}
                    user = demo if (u==demo["username"] and p==demo["password"]) else None
                if not user: st.error("用户不存在"); st.stop()
                if is_real_db:
                    if not verify_pw(p, user["password_salt"], user["password_hash"]):
                        st.error("密码错误"); st.stop()
                st.session_state["logged_in"] = True
                st.session_state["me"] = {
                    "user_id": user.get("username"),
                    "username": user.get("username"),
                    "nickname": user.get("nickname", user.get("username")),
                    "role": user.get("role", "游客"),
                    "avatar": user.get("avatar") or DEFAULT_AVATAR,
                }
                st.success(f"✅ 欢迎回来 {user['nickname']}！")
                st.rerun()
    
    with tab_r:
        with st.form("register"):
            c1, c2 = st.columns(2)
            with c1: ru = st.text_input("用户名 (唯一)")
            with c2: rk = st.text_input("昵称 (显示名)")
            rp = st.text_input("密码 (至少6位)", type="password")
            rr = st.radio("身份", ["画师", "雇主", "游客"], horizontal=True)
            rav = st.file_uploader("📸 上传头像（可跳过，默认小兔子）", type=["png","jpg","jpeg"], key="rav")
            if st.form_submit_button("🎉 立即注册"):
                if not ru or not rk or len(rp) < 6: st.error("必填项未完成，密码至少6位"); st.stop()
                if is_real_db:
                    if db['users'].find_one({"username": ru}): st.error("用户名已存在"); st.stop()
                    salt, h = hash_pw(rp)
                    avatar = file_to_b64(rav) if rav else DEFAULT_AVATAR
                    db['users'].insert_one({
                        "username": ru, "password_salt": salt, "password_hash": h,
                        "nickname": rk, "role": rr, "avatar": avatar,
                        "created_at": now(),
                    })
                st.session_state["logged_in"] = True
                st.session_state["me"] = {
                    "user_id": ru, "username": ru, "nickname": rk,
                    "role": rr, "avatar": file_to_b64(rav) if rav else DEFAULT_AVATAR,
                }
                st.success(f"🎉 注册成功！{rk} 欢迎加入绘梦次元~")
                st.rerun()
    
    # Demo 登录按钮
    st.caption("快速体验: 用户名 `栗子` 密码 `123456`")
    st.stop()

# ══════════════ LOGGED IN VIEW ══════════════
me = st.session_state["me"]
uid = me["user_id"]
nick = me["nickname"]
role = me["role"]
avatar = me.get("avatar") or DEFAULT_AVATAR

# 状态栏
status_col, chat_col, user_col = st.columns([3, 1, 2])
with status_col:
    if is_real_db: st.success("✅ 云端数据库已连接 · 实时同步")
    else: st.warning("⚠️ 演示模式")
with chat_col:
    st.metric("💬 消息", int(r.llen(chat_key()) or 0) if is_real_db else 0)
with user_col:
    a1, a2, a3 = st.columns([1, 2, 1])
    with a1: st.markdown(f'<img src="{avatar}" width="60" style="border-radius:50%;border:2px solid #FF69B4;">', unsafe_allow_html=True)
    with a2:
        rc = {"画师":"#FF69B4","雇主":"#2b5cff","游客":"#888"}.get(role,"#888")
        st.markdown(f"**{nick}** <span class='role-chip' style='background:{rc};color:white;'>{role}</span>", unsafe_allow_html=True)
        st.caption(f"@{uid}")
    with a3:
        if st.button("🚪 登出"):
            st.session_state["logged_in"] = False
            st.session_state["me"] = None
            st.rerun()

# ── 个人资料修改 ──
with st.expander("⚙️ 修改我的资料"):
    if is_real_db:
        cur = db['users'].find_one({"username": uid}) or {}
    else:
        cur = {"nickname": nick, "role": role, "avatar": avatar}
    
    up_col, av_col = st.columns([2, 1])
    with up_col:
        new_nick = st.text_input("昵称", value=cur.get("nickname", nick))
        new_role = st.radio("身份", ["画师","雇主","游客"], index=["画师","雇主","游客"].index(cur.get("role",role)), horizontal=True)
        new_pw = st.text_input("改密码 (留空不改)", type="password")
    with av_col:
        new_av_file = st.file_uploader("换头像", type=["png","jpg","jpeg"], key="update_av")
        if new_av_file:
            st.markdown(f'<img src="{file_to_b64(new_av_file)}" width="100" style="border-radius:50%;">', unsafe_allow_html=True)
    
    if st.button("💾 保存修改"):
        updates = {"nickname": new_nick, "role": new_role}
        if new_av_file:
            updates["avatar"] = file_to_b64(new_av_file)
            st.session_state["me"]["avatar"] = updates["avatar"]
        if new_pw:
            salt, h = hash_pw(new_pw, cur.get("password_salt"))
            updates["password_salt"] = salt
            updates["password_hash"] = h
        if is_real_db:
            db['users'].update_one({"username": uid}, {"$set": updates})
        st.session_state["me"]["nickname"] = new_nick
        st.session_state["me"]["role"] = new_role
        st.success("✅ 已保存！"); st.rerun()

st.markdown("---")

# ══════════════ TABS ══════════════
tabs = st.tabs(["🎨 画师展厅", "📝 约稿大厅", "🏆 热度榜", "💬 聊天室", "👤 我的"])

# ──────────── TAB1 画师展厅 ────────────
with tabs[0]:
    st.markdown("### 🎨 画师展厅")
    
    if role == "画师":
        me_art_doc = db['artists'].find_one({"user_id": uid}) if is_real_db else None
        
        with st.expander("🪪 我要入驻 / 更新资料", expanded=(not me_art_doc)):
            with st.form("join"):
                c1, c2 = st.columns(2)
                with c1:
                    default_name = me_art_doc.get("name", nick) if me_art_doc else nick
                    j_name = st.text_input("艺名 *", value=default_name)
                with c2:
                    default_tags = me_art_doc.get("tags", ["赛璐璐"]) if me_art_doc else ["赛璐璐"]
                    j_tags = st.multiselect("擅长风格 *", ["赛璐璐","厚涂","日系","古风","同人","兽设","Q版","萌宠","写实","Vocaloid"], default=default_tags)
                default_intro = me_art_doc.get("intro", "") if me_art_doc else ""
                j_intro = st.text_area("个人简介 / 画风经历", value=default_intro)
                default_biz = me_art_doc.get("business", []) if me_art_doc else []
                j_biz = st.multiselect("服务业务", ["头像","立绘","插画","表情包","条漫","封面","同人志","委托"], default=default_biz)
                st.caption("💡 作品上传请到下面「🖼️ 我的作品管理」单独操作")
                if st.form_submit_button("🎉 保存主页资料"):
                    if not j_name or not j_tags: st.error("艺名和风格必填"); st.stop()
                    doc = {"name":j_name,"user_id":uid,"nickname":nick,"tags":j_tags,"intro":j_intro,"business":j_biz,"avatar":avatar,"joined_at":now()}
                    if me_art_doc and me_art_doc.get("portfolio"):
                        doc["portfolio"] = me_art_doc["portfolio"]
                    else:
                        doc["portfolio"] = []
                    if is_real_db:
                        if me_art_doc: db['artists'].update_one({"_id":me_art_doc["_id"]}, {"$set":doc})
                        else: doc["_id"]="A_"+uid; db['artists'].insert_one(doc)
                    bump_hot(j_name, 10)
                    st.success(f"🎉 {j_name} 主页资料已保存！"); st.rerun()
        
        if me_art_doc or is_real_db:
            st.markdown("---")
            st.markdown("#### 🖼️ 我的作品管理（上传后所有人可见）")
            
            up_col, info_col = st.columns([2, 1])
            with up_col:
                new_works = st.file_uploader(
                    "📤 上传新作品（可多选，自动压缩到 800px / JPEG85）",
                    type=["png","jpg","jpeg","webp"],
                    accept_multiple_files=True,
                    key="upload_new_works"
                )
                if new_works:
                    col1, col2 = st.columns([1, 1])
                    with col1:
                        if st.button(f"✅ 确认上传 {len(new_works)} 张作品", type="primary", key="confirm_upload"):
                            added = 0
                            for f in new_works:
                                try:
                                    src = file_to_b64(f)
                                    if src:
                                        work_item = {"name": f.name, "likes": 0, "src": src, "uploaded_at": now()}
                                        if is_real_db and me_art_doc:
                                            db['artists'].update_one({"_id": me_art_doc["_id"]}, {"$push": {"portfolio": work_item}})
                                        added += 1
                                except Exception as e:
                                    st.error(f"上传 {f.name} 失败: {e}")
                            if added > 0:
                                bump_hot(nick, added * 3)
                                st.success(f"✅ 成功上传 {added} 张作品！刷新页面即可看到~")
                                st.rerun()
                    with col2:
                        st.caption("预览：")
                        prevs = st.columns(min(4, len(new_works)))
                        for idx, f in enumerate(new_works):
                            with prevs[idx % len(prevs)]:
                                try:
                                    st.image(f, caption=f.name, use_container_width=True)
                                except: pass
            
            cur_port = (me_art_doc.get("portfolio", []) if me_art_doc else []) or []
            works_with_img = [(i, p) for i, p in enumerate(cur_port) if p.get("src")]
            with info_col:
                st.metric("📚 已上传作品", len(works_with_img))
                st.metric("👍 总点赞", sum(p.get("likes",0) for _,p in works_with_img))
            
            if works_with_img:
                st.markdown("##### 📂 我已上传的作品")
                cols = st.columns(min(4, len(works_with_img)))
                for idx, (orig_idx, p) in enumerate(works_with_img):
                    with cols[idx % len(cols)]:
                        st.markdown(f'<img src="{p["src"]}" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;box-shadow:0 2px 6px rgba(0,0,0,0.1);">', unsafe_allow_html=True)
                        st.caption(f"👍 {p.get('likes',0)} · {p.get('name','')}")
                        if st.button(f"🗑️ 删除", key=f"del_w_{orig_idx}"):
                            if is_real_db and me_art_doc:
                                db['artists'].update_one({"_id": me_art_doc["_id"]}, {"$pull": {"portfolio": {"src": p["src"]}}})
                            st.success("已删除"); st.rerun()
            else:
                st.info("👆 还没上传过作品，用上面的文件选择器选几张，点「确认上传」吧！")
    
    artists = list(db['artists'].find({})) if is_real_db else []
    
    search_col, filter_col = st.columns([3, 1])
    with search_col:
        search_q = st.text_input("🔍 搜索画师（艺名/标签/风格）", placeholder="例：赛璐璐 / 栗子 / 厚涂")
    with filter_col:
        sort_by = st.selectbox("排序", ["最新入驻", "热度从高到低", "作品最多"])
    
    if search_q:
        q = search_q.strip().lower()
        artists = [a for a in artists if
                   q in a.get('name','').lower() or
                   any(q in t.lower() for t in a.get('tags',[])) or
                   q in a.get('intro','').lower()]
    
    if sort_by == "热度从高到低":
        artists.sort(key=lambda a: sum(p.get('likes',0) for p in a.get('portfolio',[])), reverse=True)
    elif sort_by == "作品最多":
        artists.sort(key=lambda a: len([p for p in a.get('portfolio',[]) if p.get('src')]), reverse=True)
    
    if not artists: st.info("😢 没找到匹配的画师~")
    
    for art in artists:
        likes = sum(p.get('likes',0) for p in art.get('portfolio',[]))
        av = art.get("avatar") or DEFAULT_AVATAR
        aid = art.get("_id", "")
        
        if st.session_state.get("view_artist_id") == aid:
            with st.container():
                bk_col, hd_col = st.columns([1, 5])
                with bk_col:
                    if st.button("⬅️ 返回列表", key=f"bk_{aid}"):
                        st.session_state["view_artist_id"] = None; st.rerun()
                with hd_col:
                    st.markdown(f"## 🎨 {art.get('name','')} 的主页")
            
            top_av, top_info = st.columns([1, 3])
            with top_av:
                st.markdown(f'<img src="{av}" width="160" style="border-radius:50%;border:4px solid #FF69B4;box-shadow:0 4px 12px rgba(255,105,180,0.3);">', unsafe_allow_html=True)
                st.caption(f"👤 @{art.get('user_id','')} · 📅 {art.get('joined_at','-')}")
            with top_info:
                st.markdown(f"**{' / '.join(art.get('tags',[]))}**")
                if art.get("intro"): st.write(art["intro"])
                bc = "".join([f'<span class="biz-chip">{b}</span>' for b in art.get("business",[])])
                if bc: st.markdown(bc, unsafe_allow_html=True)
                m1, m2, m3 = st.columns(3)
                m1.metric("👍 总点赞", likes)
                works = [p for p in art.get('portfolio',[]) if p.get('src')]
                m2.metric("🖼️ 作品数", len(works))
                if is_real_db:
                    msg_cnt = db['messages'].count_documents({"target_type":"artist","target_id":aid})
                else: msg_cnt = 0
                m3.metric("💬 留言", msg_cnt)
            
            if works:
                st.markdown("---")
                st.markdown("##### 🖼️ 作品墙（点击可放大）")
                wc = st.columns(min(4, len(works)))
                for idx, p in enumerate(works):
                    with wc[idx % len(wc)]:
                        st.markdown(f'<a href="{p["src"]}" target="_blank"><img src="{p["src"]}" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;box-shadow:0 2px 6px rgba(0,0,0,0.1);cursor:pointer;"></a>', unsafe_allow_html=True)
                        lk_col, dl_col = st.columns(2)
                        with lk_col:
                            st.caption(f"👍 {p.get('likes',0)}")
                        with dl_col:
                            if st.button("赞👍", key=f"lk_w_{aid}_{idx}"):
                                if is_real_db:
                                    db['artists'].update_one({"_id":aid,"portfolio.src":p['src']}, {"$inc":{"portfolio.$.likes":1}})
                                bump_hot(art.get("name",""), 1); st.rerun()
            
            st.markdown("---")
            st.markdown("##### 💬 留言板")
            render_messages("artist", aid)
            st.stop()
        
        with st.container():
            left, right = st.columns([1, 3])
            with left:
                st.markdown(f'<a href="#" style="text-decoration:none;" title="点击查看主页"><img src="{av}" width="120" style="border-radius:50%;border:3px solid #FF69B4;cursor:pointer;"></a>', unsafe_allow_html=True)
                if st.button(f"👤 {art.get('name','')} 的主页", key=f"view_{aid}"):
                    st.session_state["view_artist_id"] = aid; st.rerun()
                st.caption(f"👍 {likes} · 📅 {art.get('joined_at','-')}")
            with right:
                st.markdown(f"**{' / '.join(art.get('tags',[]))}**")
                if art.get("intro"): st.write(art["intro"])
                if art.get("business"):
                    st.markdown("".join([f'<span class="biz-chip">{b}</span>' for b in art["business"]]), unsafe_allow_html=True)
            port = art.get("portfolio", []) or []
            imgs = [p for p in port if p.get("src")]
            if imgs:
                st.markdown("##### 🖼️ 作品集合")
                cols = st.columns(min(3, len(imgs)))
                for idx, p in enumerate(imgs):
                    with cols[idx % len(cols)]:
                        st.markdown(f'<img src="{p["src"]}" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;box-shadow:0 2px 6px rgba(0,0,0,0.1);">', unsafe_allow_html=True)
                        st.caption(f"👍 {p.get('likes',0)}")
            lk, _ = st.columns([1, 4])
            with lk:
                if st.button(f"👍 点赞 {likes}", key=f"lk_{aid}"):
                    if is_real_db: db['artists'].update_one({"_id":aid}, {"$inc":{"portfolio.0.likes":1}})
                    bump_hot(art.get("name",""), 1); st.rerun()
        st.divider()

# ──────────── TAB2 约稿大厅 ────────────
with tabs[1]:
    st.markdown("### 📝 约稿大厅")
    
    if role == "雇主":
        with st.expander("📣 发布新征集 / 补充资料", expanded=False):
            refs_cache = st.session_state.setdefault("post_refs_cache", [])
            
            ref_files = st.file_uploader(
                "🖼️ 先选参考图/角色图/风格示例（可多选）",
                type=["png","jpg","jpeg","webp"],
                accept_multiple_files=True,
                key="new_post_refs"
            )
            if ref_files and st.button("➕ 确认参考图（加入缓存）", key="add_refs"):
                for f in ref_files:
                    try:
                        src = file_to_b64(f)
                        if src and src not in refs_cache:
                            refs_cache.append(src)
                    except: pass
                st.session_state["post_refs_cache"] = refs_cache
                st.success(f"✅ 已添加 {len(refs_cache)} 张参考图到缓存"); st.rerun()
            
            if refs_cache:
                st.markdown(f"**📎 已选参考图 ({len(refs_cache)} 张)**")
                rc = st.columns(min(4, len(refs_cache)))
                for i, src in enumerate(refs_cache):
                    with rc[i % len(rc)]:
                        st.markdown(f'<img src="{src}" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:6px;">', unsafe_allow_html=True)
                        if st.button("❌ 移除", key=f"rm_ref_{i}"):
                            refs_cache.pop(i)
                            st.session_state["post_refs_cache"] = refs_cache
                            st.rerun()
                if st.button("🗑️ 清空所有参考图", key="clear_refs"):
                    st.session_state["post_refs_cache"] = []
                    st.rerun()
            
            with st.form("post"):
                c1, c2 = st.columns(2)
                with c1: c_title = st.text_input("征集标题 *", placeholder="例：约我家猫的Q版头像")
                with c2: c_budget = st.number_input("预算(元) *", min_value=50, max_value=50000, value=500, step=100)
                c_req = st.text_area("详细要求 *", placeholder="画风/尺寸/用途/截止...")
                c_tags = st.multiselect("偏好风格", ["赛璐璐","厚涂","日系","古风","Q版","写实"])
                c_contact = st.text_input("联系方式", placeholder="VX/QQ/邮箱")
                st.caption(f"📎 参考图: {len(refs_cache)} 张（在上面选好再发布）")
                if st.form_submit_button("🚀 立即发布"):
                    if not c_title or not c_req: st.error("必填项未填"); st.stop()
                    refs = list(refs_cache)
                    if is_real_db:
                        db['commissions'].insert_one({
                            "_id":"C_"+uid+"_"+str(int(time.time())), "employer_name":nick,
                            "employer_id":uid, "title":c_title, "requirements":c_req,
                            "budget":c_budget, "tags":c_tags, "references":refs,
                            "contact":c_contact, "status":"open", "applicants":[], "created_at":now(),
                        })
                    st.session_state["post_refs_cache"] = []
                    st.success("✅ 已发布！"); st.rerun()
    
    orders = list(db['commissions'].find({}).sort("budget",-1)) if is_real_db else []
    
    sc1, sc2 = st.columns([3, 1])
    with sc1:
        o_search = st.text_input("🔍 搜索约稿（标题/雇主/预算/风格）", placeholder="例：猫 / 栗子 / 古风")
    with sc2:
        status_filter = st.selectbox("状态筛选", ["全部", "🟢 招募中", "🔴 已关闭"])
    
    if o_search:
        q = o_search.strip().lower()
        orders = [o for o in orders if
                  q in o.get('title','').lower() or
                  q in o.get('employer_name','').lower() or
                  q in o.get('requirements','').lower() or
                  any(q in t.lower() for t in o.get('tags',[])) or
                  q in str(o.get('budget',''))]
    if status_filter == "🟢 招募中":
        orders = [o for o in orders if o.get('status','open') == 'open']
    elif status_filter == "🔴 已关闭":
        orders = [o for o in orders if o.get('status','') == 'closed']
    
    if not orders: st.info("😢 没找到匹配的征集~")
    
    for o in orders:
        oid = o.get("_id","")
        badge = {"open":"🟢 招募中","closed":"🔴 已关闭","in_progress":"🟡 进行中"}.get(o.get("status","open"),"🟢")
        em_col, hd_col = st.columns([1, 5])
        with em_col:
            if st.button(("📂 展开详情" if st.session_state.get("view_commission_id") != oid else "📂 收起"), key=f"vw_c_{oid}"):
                if st.session_state.get("view_commission_id") == oid:
                    st.session_state["view_commission_id"] = None
                else:
                    st.session_state["view_commission_id"] = oid
                st.rerun()
        with hd_col:
            st.markdown(f"### {badge} ¥{o.get('budget',0)} · {o.get('title','未命名')}")
        st.caption(f"💼 雇主：{o.get('employer_name','匿名')} · {o.get('created_at','')} · 风格：{'/'.join(o.get('tags',[]))}")
        st.write(o.get("requirements",""))
        
        if st.session_state.get("view_commission_id") == oid:
            refs = o.get("references", []) or []
            if refs:
                st.markdown("##### 🖼️ 雇主提供的参考图")
                cols = st.columns(min(4, len(refs)))
                for idx, src in enumerate(refs):
                    with cols[idx % len(cols)]:
                        st.markdown(f'<img src="{src}" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;">', unsafe_allow_html=True)
            apps = o.get("applicants", []) or []
            st.markdown("---")
            app_col, hire_col = st.columns([2, 2])
            with app_col:
                st.markdown(f"##### ✍️ 申请的画师（{len(apps)}人）")
                if apps:
                    for a in apps:
                        st.markdown(f"- 🎨 **{a.get('artist_name','')}** · 申请于 {a.get('applied_at','')}")
                else:
                    st.caption("暂无申请~")
            with hire_col:
                if role == "画师" and o.get("status")=="open":
                    if st.button("✋ 我要接单！", key=f"app_{oid}", type="primary"):
                        exists = [a for a in apps if a.get("user_id")==uid]
                        if exists: st.warning("你已申请过"); st.stop()
                        if is_real_db:
                            db['commissions'].update_one({"_id":oid}, {"$addToSet":{"applicants":{"user_id":uid,"artist_name":nick,"applied_at":now()}}})
                        bump_hot(nick, 5)
                        st.success("🎉 申请成功！下方留言板打个招呼吧~"); st.rerun()
                if role == "雇主" and o.get("employer_id")==uid and o.get("status")=="open":
                    if st.button("🔒 关闭此征集", key=f"cl_{oid}"):
                        if is_real_db: db['commissions'].update_one({"_id":oid}, {"$set":{"status":"closed"}})
                        st.rerun()
            if o.get("contact"):
                st.markdown("---")
                st.markdown(f"📞 **雇主联系方式**: {o.get('contact')}")
            st.markdown("---")
            st.markdown("##### 💬 留言交流区（画师和雇主都能留言）")
            render_messages("commission", oid)
        st.divider()

# ──────────── TAB3 热度榜 ────────────
with tabs[2]:
    st.markdown("### 🏆 画师热度实时榜")
    st.caption("Redis Sorted Set · 点赞+1 / 申请+5 / 入驻+10")
    if st.button("🔄 刷新"): st.rerun()
    if is_real_db:
        try: top = r.zrevrange('drawverse_rank', 0, -1, withscores=True)
        except: top = []
    else: top = [("吉娃娃大王",120),("栗子",85),("小鱼",45),("其他画师",30)]
    if not top: st.info("暂无数据")
    else:
        mx = max(int(s) for _,s in top)
        for i,(name,score) in enumerate(top):
            score = int(score); medal = ["🥇","🥈","🥉"][i] if i<3 else f"#{i+1}"
            pct = int(score/mx*100); c = ["#FFD700","#C0C0C0","#CD7F32"]+["#FFB6C1"]*(len(top)-3)
            st.markdown(f"""
            <div style="margin-bottom:12px;">
                <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                    <span style="font-size:18px;font-weight:bold;">{medal} {name}</span>
                    <span style="color:{c[i]};font-weight:bold;">🔥 {score}</span>
                </div>
                <div style="background:#f0f0f0;border-radius:8px;height:12px;overflow:hidden;">
                    <div style="background:linear-gradient(90deg,{c[i]},{c[i]}99);width:{pct}%;height:100%;border-radius:8px;"></div>
                </div>
            </div>""", unsafe_allow_html=True)

# ──────────── TAB4 聊天室 ────────────
with tabs[3]:
    st.markdown("### 💬 实时聊天室")
    st.caption("Redis List · 朋友之间互动，最多保留最近200条")
    msgs = get_msgs()
    for m in msgs:
        is_me = m.get("uid") == uid
        rbadge = {"画师":"🎨","雇主":"💼","游客":"👀"}.get(m.get("role",""),"")
        cls = "chat-me" if is_me else "chat-other"
        st.markdown(f"""<div style="{'text-align:right;' if is_me else ''}">
            <div class="chat-bubble {cls}">
                <div style="font-size:11px;opacity:0.7;margin-bottom:2px;">{rbadge} {m.get('name','')} · {m.get('t','')}</div>
                {m.get('text','')}
            </div></div>""", unsafe_allow_html=True)
    with st.form("chat", clear_on_submit=True):
        c1, c2 = st.columns([5,1])
        with c1: text = st.text_input("说点什么...", label_visibility="collapsed")
        with c2:
            if st.form_submit_button("📤"): send_msg(text); st.rerun()
    st.caption("快发:")
    exps = ["哈喽~","接单滴滴","求约稿！","太强了666","蹲大佬","价格好商量"]
    ec = st.columns(len(exps))
    for i,e in enumerate(exps):
        with ec[i]:
            if st.button(e, key=f"ex_{i}"): send_msg(e); st.rerun()

# ──────────── TAB5 我的 ────────────
with tabs[4]:
    st.markdown("### 👤 我的工作台")
    col_av, col_info = st.columns([1, 3])
    with col_av:
        st.markdown(f'<img src="{avatar}" width="140" style="border-radius:50%;border:4px solid #FF69B4;box-shadow:0 4px 12px rgba(255,105,180,0.3);">', unsafe_allow_html=True)
    with col_info:
        st.markdown(f"**{nick}** · @{uid} · 身份 **{role}**")
        st.code(f"数据库: {'云端✅' if is_real_db else '演示⚠️'}\nuser_id: {uid}\nrole: {role}\n登录时间: {now()}")
    
    st.markdown("---")
    if role == "雇主":
        st.markdown("#### 📣 我发布的征集")
        my_orders = list(db['commissions'].find({"employer_id":uid}).sort("created_at",-1)) if is_real_db else []
        if not my_orders: st.info("还没发过~ 去约稿大厅发一个！")
        for o in my_orders:
            with st.expander(f"{'🟢' if o.get('status')=='open' else '🔴'} ¥{o.get('budget')} - {o.get('title')}"):
                st.write(f"**要求**: {o.get('requirements')}")
                apps = o.get("applicants",[]) or []
                st.markdown(f"##### ✍️ 申请画师 ({len(apps)}人)")
                for a in apps: st.markdown(f"- 🎨 **{a.get('artist_name')}** · {a.get('applied_at')}")
    
    elif role == "画师":
        st.markdown("#### 🎨 我的主页状态")
        me_art = db['artists'].find_one({"user_id":uid}) if is_real_db else None
        if not me_art: st.warning("⚠️ 还没入驻！去 Tab1 → 「我要入驻」吧！")
        else:
            likes = sum(p.get('likes',0) for p in me_art.get('portfolio',[]))
            st.success(f"✅ 入驻画师 **{me_art.get('name')}** · 总点赞 👍 {likes}")
            if me_art.get("tags"): st.markdown(f"**风格:** {'/'.join(me_art['tags'])}")
            if me_art.get("business"): st.markdown(f"**业务:** {'/'.join(me_art['business'])}")
            imgs = [p for p in me_art.get("portfolio",[]) if p.get("src")]
            if imgs:
                st.markdown("##### 🖼️ 我的作品")
                cols = st.columns(min(3,len(imgs)))
                for idx,p in enumerate(imgs):
                    with cols[idx%len(cols)]:
                        st.markdown(f'<img src="{p["src"]}" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;">', unsafe_allow_html=True)
                        st.caption(f"👍 {p.get('likes',0)}")
        st.markdown("#### ✋ 我申请的约稿")
        applied = list(db['commissions'].find({"applicants.user_id":uid})) if is_real_db else []
        if not applied: st.caption("暂无申请~")
        for a in applied: st.markdown(f"- 📋 ¥{a.get('budget')} **{a.get('title')}** · {a.get('employer_name')}")

# ── Footer ──
st.markdown("---")
c1,c2,c3,c4 = st.columns(4)
arts = list(db['artists'].find({})) if is_real_db else []
ord_ = list(db['commissions'].find({})) if is_real_db else []
c1.metric("🎨 画师", len(arts))
c2.metric("📋 约稿", len(ord_))
c3.metric("🟢 招募中", len([o for o in ord_ if o.get("status")=="open"]))
c4.metric("💬 聊天消息", int(r.llen(chat_key()) or 0) if is_real_db else 0)
