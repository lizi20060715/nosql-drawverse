from pymongo import MongoClient
import redis, os
from pyecharts import options as opts
from pyecharts.charts import Bar, Pie, WordCloud

m = MongoClient('mongodb://localhost:27017'); db = m['AnimeArtPlatform']
r = redis.Redis(host='localhost', port=6379, decode_responses=True, protocol=2)

out = r'c:\Users\24872\Desktop\nosql结课报告\charts'
os.makedirs(out, exist_ok=True)

ranked = r.zrevrange('drawverse_rank', 0, -1, withscores=True)
names = [x[0] for x in ranked]
scores = [int(x[1]) for x in ranked]
c1 = Bar().add_xaxis(names).add_yaxis('热度值', scores).set_global_opts(title_opts=opts.TitleOpts(title='画师热度排行榜'))
c1.render(os.path.join(out,'01_画师热度柱状图.html'))
print('图1 ✅ 画师热度柱状图')

pipeline = [{'$group': {'_id': '$employer_name', 'budget': {'$sum': '$budget'}}}]
pie_data = [(x['_id'], x['budget']) for x in db.commissions.aggregate(pipeline)]
c2 = Pie().add('', pie_data, radius=['30%','60%']).set_global_opts(title_opts=opts.TitleOpts(title='约稿预算分布'))
c2.render(os.path.join(out,'02_约稿预算饼图.html'))
print('图2 ✅ 约稿预算饼图')

tags_all = []
for a in db.artists.find():
    for t in a.get('tags', []):
        tags_all.append((t, 100))
wc = WordCloud(init_opts=opts.InitOpts(width='800px',height='400px')).add('', tags_all, word_size_range=[20,100]).set_global_opts(title_opts=opts.TitleOpts(title='画师风格标签云'))
wc.render(os.path.join(out,'03_画师标签词云.html'))
print('图3 ✅ 画师标签词云')
print('\n全部完成！打开 charts 文件夹双击 html 即可截图')
