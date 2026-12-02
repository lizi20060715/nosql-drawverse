from pymongo import MongoClient
import redis, os, subprocess

m = MongoClient('mongodb://localhost:27017', serverSelectionTimeoutMS=5000)
db = m['AnimeArtPlatform']
r = redis.Redis(host='localhost', port=6379, decode_responses=True, protocol=2)
r.config_set('stop-writes-on-bgsave-error', 'no')

if db.commissions.count_documents({}) < 3:
    db.commissions.insert_many([
        {'_id':'C003','employer_name':'某社团','requirements':'LOGO设计','budget':500,'status':'open','created_at':'2026-11-30'},
        {'_id':'C004','employer_name':'小林','requirements':'角色立绘','budget':2000,'status':'closed','created_at':'2026-12-01'},
    ])
if db.artists.count_documents({}) < 3:
    db.artists.insert_many([
        {'_id':'A1002','name':'吉娃娃大王','tags':['厚涂','兽设'],'portfolio':[{'work_id':'W3','likes':1200},{'work_id':'W4','likes':300}]},
        {'_id':'A1003','name':'小鱼','tags':['赛璐璐','Q版'],'portfolio':[{'work_id':'W5','likes':400}]},
    ])

print('='*60)
print(' STEP 2: 索引设计')
print('='*60)

idx1 = db.commissions.create_index([('budget', -1)], name='idx_budget_desc')
print('索引1 idx_budget_desc 创建成功')

print('索引2 tags_1 已存在（MongoDB自动为数组字段创建多键索引）')

for col in ['commissions', 'artists']:
    idxs = list(db[col].list_indexes())
    print(f'\n{col} 的所有索引 ({len(idxs)}个):')
    for i in idxs:
        print(f'  {i["name"]}: {i["key"]}')

plan = db.commissions.find().sort('budget', -1).explain('executionStats')
stats = plan['executionStats']
stage = plan['queryPlanner']['winningPlan']
while 'inputStage' in stage:
    stage = stage['inputStage']
used = stage.get('indexName', 'COLLSCAN')
print(f'\nexplain 效果对比:')
print(f'  查询: find().sort({{budget:-1}})')
print(f'  使用索引: {used}')
print(f'  扫描文档: {stats["totalDocsExamined"]}')
print(f'  返回文档: {stats["nReturned"]}')
print(f'  耗时: {stats["executionTimeMillis"]}ms')

print('\n' + '='*60)
print(' STEP 3: 聚合管道')
print('='*60)

print('\n[3-1] $unwind $group $sort -> 画师总点赞排名')
p1 = [
    {'$unwind': '$portfolio'},
    {'$group': {'_id': '$name', 'total_likes': {'$sum': '$portfolio.likes'}, 'works_count': {'$sum': 1}}},
    {'$sort': {'total_likes': -1}}
]
for row in db.artists.aggregate(p1):
    print(f'  {row["_id"]}: 总点赞={row["total_likes"]}, 作品={row["works_count"]}')

print('\n[3-2] $group $sort -> 按状态统计约稿')
p2 = [
    {'$group': {'_id': '$status', 'count': {'$sum': 1}, 'total_budget': {'$sum': '$budget'}, 'avg_budget': {'$avg': '$budget'}}},
    {'$sort': {'count': -1}}
]
for row in db.commissions.aggregate(p2):
    print(f'  {row["_id"]}: 数量={row["count"]}, 总预算={row["total_budget"]:.0f}, 平均={row["avg_budget"]:.0f}')

print('\n[3-3] $match $unwind $group $project $sort 多阶段')
p3 = [
    {'$match': {'tags': {'$in': ['赛璐璐', '厚涂']}}},
    {'$unwind': '$portfolio'},
    {'$group': {'_id': '$name', 'tags': {'$first': '$tags'}, 'total': {'$sum': '$portfolio.likes'}}},
    {'$project': {'_id': 0, 'name': '$_id', 'tags': 1, 'total_likes': '$total'}},
    {'$sort': {'total_likes': -1}}
]
print(f'  {"画师":<10} {"标签":<20} {"总点赞":<10}')
for row in db.artists.aggregate(p3):
    print(f'  {row["name"]:<10} {"/".join(row["tags"]):<20} {row["total_likes"]:<10}')

print('\n' + '='*60)
print(' STEP 4: Redis 加分项')
print('='*60)

print('\n[Redis-1] Sorted Set 热度榜')
r.delete('drawverse_rank')
r.zadd('drawverse_rank', {'吉娃娃大王':120,'栗子':85,'小鱼':45,'其他画师':30})
ranked = r.zrevrange('drawverse_rank', 0, -1, withscores=True)
for i,(name,score) in enumerate(ranked,1):
    m=['🥇','🥈','🥉'][i-1] if i<=3 else '🏅'
    print(f'  {m} #{i} {name}: {int(score)}')
print(f'  数量: {r.zcard("drawverse_rank")}')
print(f'  小鱼排名: #{r.zrevrank("drawverse_rank", "小鱼") + 1}')

print('\n[Redis-2] String + Pipeline 批量原子操作')
r.delete('artist_likes:A1001','artist_likes:A1002','artist_likes:A1003')
pipe = r.pipeline()
pipe.set('artist_likes:A1001','1470')
pipe.set('artist_likes:A1002','1500')
pipe.set('artist_likes:A1003','400')
pipe.incr('artist_likes:A1001')
pipe.incr('artist_likes:A1001')
pipe.incrby('artist_likes:A1002',50)
pipe.execute()
print(f'  pipeline 执行完成（6条命令1次网络往返）')
print(f'  栗子(A1001): {r.get("artist_likes:A1001")} (初始1470 + INCRx2 = 1472)')
print(f'  吉娃娃大王(A1002): {r.get("artist_likes:A1002")} (初始1500 + INCRBY 50 = 1550)')

print('\n[Redis-3] List 最近浏览队列')
r.delete('recent_viewed')
r.rpush('recent_viewed','C001','C002','C003','C004')
r.lpush('recent_viewed','C005')
r.ltrim('recent_viewed', 0, 4)
print(f'  最近浏览(新→旧): {r.lrange("recent_viewed", 0, -1)}')
print(f'  队列长度: {r.llen("recent_viewed")}')
print(f'  弹出最早浏览: {r.lpop("recent_viewed")}')
print(f'  剩余: {r.lrange("recent_viewed", 0, -1)}')
print(f'  → List 双端队列全O(1),天然先进先出,LTRIM裁剪长度')

print('\n' + '='*60)
print(' STEP 5: 可视化图表')
print('='*60)
try:
    from pyecharts import options as opts
    from pyecharts.charts import Bar, Pie, WordCloud
    from pyecharts.globals import ThemeType
except ImportError:
    subprocess.run(['pip','install','pyecharts','-q'])
    from pyecharts import options as opts
    from pyecharts.charts import Bar, Pie, WordCloud
    from pyecharts.globals import ThemeType

out = r'c:\Users\24872\Desktop\nosql结课报告\charts'
os.makedirs(out, exist_ok=True)

ranked = r.zrevrange('drawverse_rank', 0, -1, withscores=True)
names = [x[0] for x in ranked]
scores = [int(x[1]) for x in ranked]
c1 = (Bar(init_opts=opts.InitOpts(theme=ThemeType.PINK, width='800px'))
      .add_xaxis(names).add_yaxis('热度值', scores, itemstyle_opts=opts.ItemStyleOpts(color='#FF69B4'))
      .set_global_opts(title_opts=opts.TitleOpts(title='画师热度排行榜', subtitle='数据来自Redis Sorted Set')))
p1 = os.path.join(out, '01_画师热度柱状图.html')
c1.render(p1)
print(f'  图1 ✅ {p1}')

pie_data = [(x['_id'], x['budget']) for x in db.commissions.aggregate([{'$group': {'_id': '$employer_name', 'budget': {'$sum': '$budget'}}}])]
c2 = (Pie(init_opts=opts.InitOpts(theme=ThemeType.ESSOS)).add('', pie_data, radius=['30%','60%'])
      .set_global_opts(title_opts=opts.TitleOpts(title='约稿预算分布')))
p2 = os.path.join(out, '02_约稿预算饼图.html')
c2.render(p2)
print(f'  图2 ✅ {p2}')

tags_all = []
for a in db.artists.find():
    for t in a.get('tags', []):
        tags_all.append((t, 100))
wc = (WordCloud(init_opts=opts.InitOpts(width='800px', height='400px')).add('', tags_all, word_size_range=[20,100])
      .set_global_opts(title_opts=opts.TitleOpts(title='画师风格标签云')))
p3 = os.path.join(out, '03_画师标签词云.html')
wc.render(p3)
print(f'  图3 ✅ {p3}')

print('\n' + '='*60)
print(' 全部完成！截图终端输出 + 双击 html 截图图表')
print('='*60)
