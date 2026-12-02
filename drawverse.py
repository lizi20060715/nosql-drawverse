import streamlit as st
from pymongo import MongoClient
import redis, os, time, uuid, base64, json
from datetime import datetime

st.set_page_config(page_title="绘梦次元", page_icon="🎨", layout="wide")

hide_st = """
<style>
#MainMenu {visibility:hidden;} footer {visibility:hidden;} header {visibility:hidden;}
img {border-radius:10px; object-fit:cover;}
.chat-bubble {padding:10px 14px; border-radius:14px; margin:4px 0; max-width:80%; font-size:14px;}
.chat-me {background:#FF69B4; color:white; margin-left:auto;}
.chat-other {background:#f0f0f0; color:#333;}
.unread-dot {display:inline-block; width:8px; height:8px; background:red; border-radius:50%; margin-left:4px;}
.work-grid {display:grid; grid-template-columns:repeat(3,1fr); gap:8px;}
.work-grid img {width:100%; aspect-ratio:1; object-fit:cover; border-radius:8px;}
</style>
"""
st.markdown(hide_st, unsafe_allow_html=True)

# ── Session Init ──
if "user_id" not in st.session_state: st.session_state["user_id"] = str(uuid.uuid4())[:8]
if "role" not in st.session_state: st.session_state["role"] = "游客"
if "nickname" not in st.session_state: st.session_state["nickname"] = ""
if "avatar_b64" not in st.session_state: st.session_state["avatar_b64"] = ""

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

def now(): return datetime.utcnow().strftime("%m-%d %H:%M")

def file_to_b64_src(file_obj):
    if file_obj is None: return ""
    b64 = base64.b64encode(file_obj.read()).decode()
    mime = file_obj.type or "image/png"
    return f"data:{mime};base64,{b64}"

def bytes_to_b64_src(data, mime="image/png"):
    if not data: return ""
    if isinstance(data, bytes):
        b64 = base64.b64encode(data).decode()
    else:
        b64 = data
    return f"data:{mime};base64,{b64}" if not data.startswith("data:") else data

def bump_hot(name, d=1):
    if is_real_db and name: r.zincrby('drawverse_rank', d, name)

def chat_key(): return "drawverse_chat"

def send_msg(text):
    if not text.strip(): return
    msg = {"uid": st.session_state["user_id"], "name": st.session_state.get("nickname","匿名"),
           "role": st.session_state.get("role","游客"), "text": text.strip(), "t": now()}
    if is_real_db:
        r.lpush(chat_key(), json.dumps(msg, ensure_ascii=False))
        r.ltrim(chat_key(), 0, 199)
    return msg

def get_msgs(limit=50):
    if is_real_db:
        raw = r.lrange(chat_key(), 0, limit-1)
        return [json.loads(x) for x in reversed(raw)]
    return [
        {"uid":"sys","name":"系统","role":"","text":"欢迎来到绘梦次元聊天室！朋友之间可以在这里互动~","t":now()},
    ]

# ═══════════════════════════ UI ═══════════════════════════
st.markdown("""
<div style="display:flex;align-items:center;margin-bottom:15px;padding-top:10px;">
    <div style="background:#FF69B4;color:white;padding:10px 15px;border-radius:10px;font-weight:bold;font-size:24px;margin-right:15px;">绘梦</div>
    <div><h2 style="margin:0;">绘梦次元 · 二次元画师约稿平台</h2>
    <p style="margin:0;color:gray;font-size:13px;">MongoDB + Redis 双存储 · 永久在线 · 支持互动</p></div>
</div>
""", unsafe_allow_html=True)

status_col, chat_col = st.columns([3, 1])
with status_col:
    if is_real_db: st.success("✅ 云端数据库已连接 · 数据实时同步")
    else: st.warning("⚠️ 演示模式（可截图用）")
with chat_col:
    unread = 0
    if is_real_db:
        try: unread = int(r.llen(chat_key()) or 0)
        except: pass
    st.metric("💬 消息", unread)

# ── Role Bar ──
st.markdown("---")
r1, r2, r3 = st.columns([1.5, 2.5, 2])
with r1:
    role = st.radio("🎭 身份", ["游客","雇主","画师"], horizontal=True, key="role_r")
    st.session_state["role"] = role
with r2:
    nick = st.text_input("💬 昵称", value=st.session_state.get("nickname",""), placeholder="起个名字", key="nick")
    st.session_state["nickname"] = nick
with r3:
    avf = st.file_uploader("📸 头像", type=["png","jpg","jpeg"], key="avf")
    if avf: st.session_state["avatar_b64"] = file_to_b64_src(avf)

if st.session_state.get("avatar_b64"):
    st.markdown(f'<img src="{st.session_state["avatar_b64"]}" width="60" style="border-radius:50%;border:2px solid #FF69B4;">', unsafe_allow_html=True)
st.info(f"你好 **{nick or '神秘人'}** · ID: `{st.session_state['user_id']}`")
st.markdown("---")

# ═════════════════ TABS ═════════════════
tabs = st.tabs(["🎨 画师展厅", "📝 约稿大厅", "🏆 热度榜", "💬 聊天室", "👤 我的"])

# ──────────────────── TAB1 画师展厅 ────────────────────
with tabs[0]:
    st.markdown("### 🎨 画师展厅")
    
    # ── 入驻表单（画师可见） ──
    if role == "画师":
        with st.expander("🪪 我要入驻 / 更新主页", expanded=False):
            with st.form("join"):
                c1, c2 = st.columns(2)
                with c1: j_name = st.text_input("艺名 *", value=nickname)
                with c2: j_tags = st.multiselect("擅长风格 *", ["赛璐璐","厚涂","日系","古风","同人","兽设","Q版","萌宠","写实","Vocaloid"], default=["赛璐璐"])
                j_intro = st.text_area("个人简介 / 画风经历", placeholder="例：画圈3年，擅长萌系少女，日结稳定")
                j_biz = st.multiselect("服务业务", ["头像","立绘","插画","表情包","条漫","封面","同人志","委托"])
                j_port = st.file_uploader("🖼️ 上传代表作品（可多选，会展示在主页）", type=["png","jpg","jpeg"], accept_multiple_files=True, key="jport")
                if st.form_submit_button("🎉 发布主页"):
                    if not j_name or not j_tags: st.error("艺名和风格必填"); st.stop()
                    portfolio = []
                    for f in (j_port or []):
                        portfolio.append({"name":f.name, "likes":0, "src":file_to_b64_src(f)})
                    if not portfolio:
                        portfolio = [{"name":"代表作品1", "likes":0, "src":""}]
                    doc = {
                        "name":j_name, "nickname":nick, "user_id":st.session_state["user_id"],
                        "tags":j_tags, "intro":j_intro, "business":j_biz,
                        "portfolio":portfolio, "joined_at":now(),
                    }
                    if st.session_state.get("avatar_b64"): doc["avatar"] = st.session_state["avatar_b64"]
                    if is_real_db:
                        existing = db['artists'].find_one({"user_id": st.session_state["user_id"]})
                        if existing:
                            db['artists'].update_one({"_id":existing["_id"]}, {"$set":doc})
                        else:
                            doc["_id"] = "A_" + st.session_state["user_id"]
                            db['artists'].insert_one(doc)
                    bump_hot(j_name, 10)
                    st.success(f"🎉 {j_name} 入驻成功！"); st.rerun()
    
    # ── 画师列表 ──
    artists = list(db['artists'].find({})) if is_real_db else []
    if not artists:
        st.info("暂无画师，切「画师」身份入驻吧！")
    
    for art in artists:
        with st.container():
            left, right = st.columns([1, 3])
            with left:
                av = art.get("avatar","")
                if av:
                    st.markdown(f'<img src="{av}" width="120" style="border-radius:50%;border:3px solid #FF69B4;">', unsafe_allow_html=True)
                else:
                    st.markdown("### 🎨")
                st.caption(f"**{art.get('name','')}**")
                likes = sum(p.get('likes',0) for p in art.get('portfolio',[]))
                st.caption(f"👍 {likes} · 📅 {art.get('joined_at','-')}")
            with right:
                st.markdown(f"**{' / '.join(art.get('tags',[]))}**")
                if art.get("intro"): st.write(art["intro"])
                if art.get("business"):
                    biz_html = " ".join([f'<span style="background:#FFE4F1;color:#FF69B4;padding:2px 8px;border-radius:10px;font-size:12px;margin:2px;">{b}</span>' for b in art["business"]])
                    st.markdown(biz_html, unsafe_allow_html=True)
            
            # 作品网格
            port = art.get("portfolio", []) or []
            if port:
                st.markdown("##### 🖼️ 作品集合")
                imgs = [p.get("src","") for p in port if p.get("src","")]
                if imgs:
                    cols = st.columns(min(3, len(imgs)))
                    for idx, src in enumerate(imgs):
                        with cols[idx % len(cols)]:
                            st.markdown(f'<img src="{src}" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;box-shadow:0 2px 6px rgba(0,0,0,0.1);">', unsafe_allow_html=True)
                            st.caption(f"👍 {port[idx].get('likes',0)}")
                else:
                    st.caption("（作品未上传图片）")
            
            # 点赞按钮
            lk, ap = st.columns([1, 1])
            with lk:
                if st.button(f"👍 点赞  {likes}", key=f"lk_{art.get('_id','')}"):
                    if is_real_db: db['artists'].update_one({"_id":art["_id"]}, {"$inc":{"portfolio.0.likes":1}})
                    bump_hot(art.get("name",""), 1)
                    st.rerun()
            with ap:
                if role == "画师" and st.button("✋ 我要接单", key=f"ap_{art.get('_id','')}"):
                    st.info("去约稿大厅点「我要接单」哦~")
        st.divider()

# ──────────────────── TAB2 约稿大厅 ────────────────────
with tabs[1]:
    st.markdown("### 📝 约稿大厅")
    
    # 发布表单
    if role == "雇主":
        with st.expander("📣 发布新征集 / 补充资料", expanded=False):
            with st.form("post"):
                c1, c2 = st.columns(2)
                with c1: c_title = st.text_input("征集标题 *", placeholder="例：约我家猫的Q版头像")
                with c2: c_budget = st.number_input("预算(元) *", min_value=50, max_value=50000, value=500, step=100)
                c_req = st.text_area("详细要求 *", placeholder="画风/尺寸/用途/截止...")
                c_tags = st.multiselect("偏好风格", ["赛璐璐","厚涂","日系","古风","Q版","写实"])
                c_refs = st.file_uploader("🖼️ 角色参考图 / 想要的风格示例（可多选）", type=["png","jpg","jpeg"], accept_multiple_files=True, key="crefs")
                c_contact = st.text_input("联系方式", placeholder="VX/QQ/邮箱")
                if st.form_submit_button("🚀 立即发布"):
                    if not c_title or not c_req: st.error("必填项未填"); st.stop()
                    refs = [file_to_b64_src(f) for f in (c_refs or [])]
                    order_id = "C_" + st.session_state["user_id"] + "_" + str(int(time.time()))
                    if is_real_db:
                        db['commissions'].insert_one({
                            "_id":order_id, "employer_name":nick or "匿名",
                            "employer_id":st.session_state["user_id"],
                            "title":c_title, "requirements":c_req, "budget":c_budget,
                            "tags":c_tags, "references":refs, "contact":c_contact,
                            "status":"open", "applicants":[], "created_at":now(),
                        })
                    st.success(f"✅ 已发布！{order_id}"); st.rerun()
    
    # 列表
    orders = list(db['commissions'].find({}).sort("budget",-1)) if is_real_db else []
    if not orders: st.info("暂无征集，切「雇主」身份发一个吧！")
    
    for o in orders:
        badge = {"open":"🟢 招募中","closed":"🔴 已关闭","in_progress":"🟡 进行中"}.get(o.get("status","open"),"🟢")
        st.markdown(f"### {badge} ¥{o.get('budget',0)}  ·  {o.get('title','未命名')}")
        st.caption(f"雇主：{o.get('employer_name','匿名')} · {o.get('created_at','')} · 风格：{'/'.join(o.get('tags',[]))}")
        st.write(o.get("requirements",""))
        
        # 参考图
        refs = o.get("references", []) or []
        if refs:
            st.markdown("##### 🖼️ 雇主提供的参考图")
            cols = st.columns(min(4, len(refs)))
            for idx, src in enumerate(refs):
                with cols[idx % len(cols)]:
                    st.markdown(f'<img src="{src}" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;">', unsafe_allow_html=True)
        
        # 申请列表 + 按钮
        apps = o.get("applicants", []) or []
        a1, a2 = st.columns([3, 1])
        with a1:
            if apps:
                st.caption(f"✍️ {len(apps)} 位画师申请：" + "、".join([f"🎨{a['artist_name']}" for a in apps]))
            else:
                st.caption("暂无申请")
        with a2:
            if role == "画师" and o.get("status")=="open":
                if st.button("✋ 我要接单", key=f"app_{o.get('_id','')}"):
                    if not nick: st.error("请先填昵称"); st.stop()
                    exists = [a for a in apps if a.get("user_id")==st.session_state["user_id"]]
                    if exists: st.warning("已申请过"); st.stop()
                    if is_real_db:
                        db['commissions'].update_one({"_id":o["_id"]}, {"$addToSet":{"applicants":{"user_id":st.session_state["user_id"],"artist_name":nick,"applied_at":now()}}})
                    bump_hot(nick, 5)
                    st.success("🎉 申请成功！去聊天室和雇主聊吧~"); st.rerun()
            elif role == "雇主" and o.get("employer_id")==st.session_state["user_id"] and o.get("status")=="open":
                if st.button("🔒 关闭", key=f"cl_{o.get('_id','')}"):
                    if is_real_db: db['commissions'].update_one({"_id":o["_id"]}, {"$set":{"status":"closed"}})
                    st.rerun()
        st.divider()

# ──────────────────── TAB3 热度榜 ────────────────────
with tabs[2]:
    st.markdown("### 🏆 画师热度实时榜")
    st.caption("Redis Sorted Set · 点赞+1 / 申请+5 / 入驻+10")
    if st.button("🔄 刷新榜单"): st.rerun()
    
    if is_real_db:
        try: top = r.zrevrange('drawverse_rank', 0, -1, withscores=True)
        except: top = []
    else: top = [("吉娃娃大王",120),("栗子",85),("小鱼",45),("其他画师",30)]
    
    if not top: st.info("暂无数据")
    else:
        mx = max(int(s) for _,s in top)
        for i,(name,score) in enumerate(top):
            score = int(score)
            medal = ["🥇","🥈","🥉"][i] if i<3 else f"#{i+1}"
            pct = int(score/mx*100)
            c = ["#FFD700","#C0C0C0","#CD7F32"] + ["#FFB6C1"]*(len(top)-3)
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

# ──────────────────── TAB4 聊天室 ────────────────────
with tabs[3]:
    st.markdown("### 💬 实时聊天室")
    st.caption("朋友之间可以在这里互动！数据存 Redis List")
    
    chat_container = st.container()
    with chat_container:
        msgs = get_msgs(100)
        if not msgs: st.info("还没人说话，说一句吧~")
        for m in msgs:
            is_me = m.get("uid") == st.session_state["user_id"]
            role_badge = {"画师":"🎨","雇主":"💼","游客":"👀","系统":"⚙️"}.get(m.get("role",""),"")
            bubble_cls = "chat-me" if is_me else "chat-other"
            align = "text-align:right;" if is_me else ""
            st.markdown(f"""<div style="{align}">
                <div class="chat-bubble {bubble_cls}">
                    <div style="font-size:11px;opacity:0.7;margin-bottom:2px;">{role_badge} {m.get('name','')} · {m.get('t','')}</div>
                    {m.get('text','')}
                </div></div>""", unsafe_allow_html=True)
    
    # 输入框
    with st.form("chat_input", clear_on_submit=True):
        c1, c2 = st.columns([5,1])
        with c1: text = st.text_input("说点什么...", placeholder="输入消息回车发送", label_visibility="collapsed")
        with c2: 
            if st.form_submit_button("📤 发送"):
                if not nick: st.error("先填昵称!"); st.stop()
                send_msg(text)
                st.rerun()
    
    # 快捷表情
    st.caption("快发:")
    exps = ["哈喽~","接单滴滴","求约稿！","太强了666","蹲一个大佬","价格好商量"]
    ec = st.columns(len(exps))
    for i,e in enumerate(exps):
        with ec[i]:
            if st.button(e, key=f"ex_{i}"):
                if not nick: st.error("先填昵称!"); st.stop()
                send_msg(e); st.rerun()

# ──────────────────── TAB5 我的 ────────────────────
with tabs[4]:
    st.markdown("### 👤 我的工作台")
    
    # 个人资料卡
    col_av, col_info = st.columns([1, 3])
    with col_av:
        if st.session_state.get("avatar_b64"):
            st.markdown(f'<img src="{st.session_state["avatar_b64"]}" width="120" style="border-radius:50%;border:3px solid #FF69B4;">', unsafe_allow_html=True)
        else:
            st.markdown("### 🙂")
    with col_info:
        st.markdown(f"**{nick or '神秘人'}** · ID `{st.session_state['user_id']}` · 身份 `{role}`")
        st.code(f"数据库: {'云端✅' if is_real_db else '演示⚠️'}\nuser_id: {st.session_state['user_id']}")
    
    st.markdown("---")
    
    if role == "雇主":
        st.markdown("#### 📣 我发布的征集")
        my_orders = list(db['commissions'].find({"employer_id":st.session_state["user_id"]}).sort("created_at",-1)) if is_real_db else []
        if not my_orders: st.info("还没发过~ 去约稿大厅发一个！")
        for o in my_orders:
            with st.expander(f"{'🟢' if o.get('status')=='open' else '🔴'} ¥{o.get('budget')} - {o.get('title')}"):
                st.write(f"**要求**: {o.get('requirements')}")
                if o.get("contact"): st.caption(f"联系方式: {o['contact']}")
                apps = o.get("applicants",[]) or []
                st.markdown(f"##### ✍️ 申请画师 ({len(apps)}人)")
                if not apps: st.caption("等待中...")
                for a in apps:
                    st.markdown(f"- 🎨 **{a.get('artist_name')}** · {a.get('applied_at')}")
    
    elif role == "画师":
        st.markdown("#### 🎨 我的主页状态")
        me = db['artists'].find_one({"user_id":st.session_state["user_id"]}) if is_real_db else None
        if not me:
            st.warning("⚠️ 还没入驻！去 Tab1 画师展厅 → 「我要入驻」吧！")
        else:
            likes = sum(p.get('likes',0) for p in me.get('portfolio',[]))
            st.success(f"✅ 入驻画师 **{me.get('name')}** · 总点赞 👍 {likes} · 入驻 {me.get('joined_at')}")
            if me.get("tags"): st.markdown(f"**风格:** {'/'.join(me['tags'])}")
            if me.get("business"): st.markdown(f"**业务:** {'/'.join(me['business'])}")
            port = me.get("portfolio",[]) or []
            if port:
                st.markdown("##### 🖼️ 我的作品")
                imgs = [p for p in port if p.get("src")]
                if imgs:
                    cols = st.columns(min(3,len(imgs)))
                    for idx,p in enumerate(imgs):
                        with cols[idx%len(cols)]:
                            st.markdown(f'<img src="{p["src"]}" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;">', unsafe_allow_html=True)
                            st.caption(f"👍 {p.get('likes',0)}")
            
            # 我申请的
            st.markdown("#### ✋ 我申请的约稿")
            applied = list(db['commissions'].find({"applicants.user_id":st.session_state["user_id"]})) if is_real_db else []
            if not applied: st.caption("暂无申请~")
            for a in applied:
                st.markdown(f"- 📋 ¥{a.get('budget')} **{a.get('title')}** · {a.get('employer_name')} · {'🟢进行中' if a.get('status')=='open' else '🔴已关'}")

# ── Footer stats ──
st.markdown("---")
c1, c2, c3, c4 = st.columns(4)
arts = list(db['artists'].find({})) if is_real_db else []
ord_ = list(db['commissions'].find({})) if is_real_db else []
c1.metric("🎨 画师", len(arts))
c2.metric("📋 约稿", len(ord_))
c3.metric("🟢 招募中", len([o for o in ord_ if o.get("status")=="open"]))
c4.metric("💬 聊天消息", int(r.llen(chat_key()) or 0) if is_real_db else 0)
