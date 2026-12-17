"""Bake what 古诗接句 and 成语接龙 read: pen-unified/games/poems.json, idioms.json and pinyin.json.

    uv run --with pypinyin python scripts/bake_poems.py            # write the three files
    uv run --with pypinyin python scripts/bake_poems.py --check    # they are what this bakes
    uv run --with pypinyin --with opencc-python-reimplemented \\
        python scripts/bake_poems.py --verify                       # every line against its corpus

The texts are in this file, each with the corpora it was taken from and checked
against. The bake adds the pinyin (pypinyin, here and never on the pen) and
writes the files; nothing is fetched to bake. --verify fetches the corpora again
(GitHub, through HTTPS_PROXY or http://127.0.0.1:7897) and fails when a poem or
an idiom is not where this file says it is.

The poems are the 75 of 附录1 of 《义务教育语文课程标准（2011年版）》 (kb<n> is
the number there; the list was read from the Ministry's own PDF,
moe.gov.cn/srcsite/A26/s8001/201112/W020220418401378158281.pdf, pages 35 to 38)
and the 古诗 of the 统编版 textbooks up to grade 4. The text of a poem is the
textbooks' reading: where 全唐诗 has an older edition, the poem's source says
so, and the simplified catalogs were followed. A line is one 句: the text is cut
at every ender and comma, a piece under four characters joins the next, and no
ender is kept.

Where a line comes from:
  kb   the number in the curriculum standard's appendix
  lhj  github.com/lhjj111/shici poems.js: 统编版 1-6 年级, with punctuation
  zs   github.com/lin1835561-droid/zhishangshici poems/*/poem.js: 统编版, 111 首
  mzh  github.com/MIZHANG08/AncientPoemsPrimary data.js: 小学生必背古诗词 75+80 首
  cp   github.com/chinese-poetry/chinese-poetry 全唐诗: traditional, turned with OpenCC

The idioms are in THUOCL_chengyu.txt (thunlp/THUOCL, with a count of how often
news uses each) and in idiom.json (pwxcoo/chinese-xinhua) both. The first shelf
was picked by hand, idioms a child in grade 4 knows. The other two are the rest
by that count, a shelf of 450 each, with only common characters (the first level
of GB2312) and without what a child's pen should not say (the characters BAD
marks, and OFF). The first and last pinyin of an idiom are read from the whole
idiom, so 拔苗助长 ends in zhang.

pinyin.json gives every common character (the first level of GB2312) and every
character of these poems and idioms its pinyin without tones, as pypinyin reads
one character alone; the page reads what was heard with it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import quote

from pypinyin import lazy_pinyin

# (title, author, where a child meets it: kb<n> is its number in the 75, then the
# textbook grades; the corpora whose text it is; its lines).
POEMS = [
    (
        "江南",
        "汉乐府",
        "kb1 一上",
        "lhj mzh zs",
        [
            "江南可采莲",
            "莲叶何田田",
            "鱼戏莲叶间",
            "鱼戏莲叶东",
            "鱼戏莲叶西",
            "鱼戏莲叶南",
            "鱼戏莲叶北",
        ],
    ),
    (
        "春晓",
        "孟浩然",
        "kb10 一下",
        "cp lhj mzh zs",
        ["春眠不觉晓", "处处闻啼鸟", "夜来风雨声", "花落知多少"],
    ),
    (
        "凉州词",
        "王翰",
        "kb11 四上",
        "cp lhj mzh zs",
        ["葡萄美酒夜光杯", "欲饮琵琶马上催", "醉卧沙场君莫笑", "古来征战几人回"],
    ),
    (
        "出塞",
        "王昌龄",
        "kb12 四上",
        "cp lhj mzh zs",
        ["秦时明月汉时关", "万里长征人未还", "但使龙城飞将在", "不教胡马度阴山"],
    ),
    (
        "芙蓉楼送辛渐",
        "王昌龄",
        "kb13 四下",
        "lhj mzh zs",
        ["寒雨连江夜入吴", "平明送客楚山孤", "洛阳亲友如相问", "一片冰心在玉壶"],
    ),
    (
        "鹿柴",
        "王维",
        "kb14 四上",
        "cp mzh zs",
        ["空山不见人", "但闻人语响", "返景入深林", "复照青苔上"],
    ),
    (
        "送元二使安西",
        "王维",
        "kb15",
        "lhj mzh zs; chinese-poetry has another edition",
        ["渭城朝雨浥轻尘", "客舍青青柳色新", "劝君更尽一杯酒", "西出阳关无故人"],
    ),
    (
        "九月九日忆山东兄弟",
        "王维",
        "kb16 三下",
        "cp lhj mzh zs",
        ["独在异乡为异客", "每逢佳节倍思亲", "遥知兄弟登高处", "遍插茱萸少一人"],
    ),
    (
        "静夜思",
        "李白",
        "kb17 一下",
        "lhj mzh zs; chinese-poetry has the Song edition (床前看月光)",
        ["床前明月光", "疑是地上霜", "举头望明月", "低头思故乡"],
    ),
    (
        "古朗月行",
        "李白",
        "kb18 一上",
        "cp lhj mzh zs",
        ["小时不识月", "呼作白玉盘", "又疑瑶台镜", "飞在青云端"],
    ),
    (
        "望庐山瀑布",
        "李白",
        "kb19 二上",
        "cp lhj mzh zs",
        ["日照香炉生紫烟", "遥看瀑布挂前川", "飞流直下三千尺", "疑是银河落九天"],
    ),
    (
        "长歌行",
        "汉乐府",
        "kb2",
        "lhj mzh zs",
        [
            "青青园中葵",
            "朝露待日晞",
            "阳春布德泽",
            "万物生光辉",
            "常恐秋节至",
            "焜黄华叶衰",
            "百川东到海",
            "何时复西归",
            "少壮不努力",
            "老大徒伤悲",
        ],
    ),
    (
        "赠汪伦",
        "李白",
        "kb20 一下",
        "cp lhj mzh zs",
        ["李白乘舟将欲行", "忽闻岸上踏歌声", "桃花潭水深千尺", "不及汪伦送我情"],
    ),
    (
        "黄鹤楼送孟浩然之广陵",
        "李白",
        "kb21",
        "lhj mzh zs; chinese-poetry has another edition",
        ["故人西辞黄鹤楼", "烟花三月下扬州", "孤帆远影碧空尽", "唯见长江天际流"],
    ),
    (
        "早发白帝城",
        "李白",
        "kb22 三上",
        "lhj mzh zs; chinese-poetry has another edition",
        ["朝辞白帝彩云间", "千里江陵一日还", "两岸猿声啼不住", "轻舟已过万重山"],
    ),
    (
        "望天门山",
        "李白",
        "kb23 三上",
        "lhj mzh zs; chinese-poetry has another edition",
        ["天门中断楚江开", "碧水东流至此回", "两岸青山相对出", "孤帆一片日边来"],
    ),
    (
        "别董大",
        "高适",
        "kb24 四上",
        "lhj mzh zs",
        ["千里黄云白日曛", "北风吹雁雪纷纷", "莫愁前路无知己", "天下谁人不识君"],
    ),
    (
        "绝句",
        "杜甫",
        "kb25 二下",
        "cp lhj mzh zs",
        ["两个黄鹂鸣翠柳", "一行白鹭上青天", "窗含西岭千秋雪", "门泊东吴万里船"],
    ),
    (
        "春夜喜雨",
        "杜甫",
        "kb26",
        "cp lhj mzh zs",
        [
            "好雨知时节",
            "当春乃发生",
            "随风潜入夜",
            "润物细无声",
            "野径云俱黑",
            "江船火独明",
            "晓看红湿处",
            "花重锦官城",
        ],
    ),
    (
        "绝句",
        "杜甫",
        "kb27 三下",
        "cp lhj mzh zs",
        ["迟日江山丽", "春风花草香", "泥融飞燕子", "沙暖睡鸳鸯"],
    ),
    (
        "江畔独步寻花",
        "杜甫",
        "kb28 四下",
        "zs; the punctuation is written from memory",
        ["黄师塔前江水东", "春光懒困倚微风", "桃花一簇开无主", "可爱深红爱浅红"],
    ),
    (
        "枫桥夜泊",
        "张继",
        "kb29",
        "lhj mzh zs; chinese-poetry has another edition",
        ["月落乌啼霜满天", "江枫渔火对愁眠", "姑苏城外寒山寺", "夜半钟声到客船"],
    ),
    (
        "敕勒歌",
        "北朝民歌",
        "kb3 二上",
        "lhj mzh zs",
        ["敕勒川，阴山下", "天似穹庐", "笼盖四野", "天苍苍，野茫茫", "风吹草低见牛羊"],
    ),
    (
        "滁州西涧",
        "韦应物",
        "kb30 三下",
        "cp lhj mzh zs",
        ["独怜幽草涧边生", "上有黄鹂深树鸣", "春潮带雨晚来急", "野渡无人舟自横"],
    ),
    (
        "游子吟",
        "孟郊",
        "kb31",
        "cp lhj mzh zs",
        ["慈母手中线", "游子身上衣", "临行密密缝", "意恐迟迟归", "谁言寸草心", "报得三春晖"],
    ),
    (
        "早春呈水部张十八员外",
        "韩愈",
        "kb32",
        "cp lhj mzh zs",
        ["天街小雨润如酥", "草色遥看近却无", "最是一年春好处", "绝胜烟柳满皇都"],
    ),
    (
        "渔歌子",
        "张志和",
        "kb33",
        "lhj mzh zs; chinese-poetry has another edition",
        ["西塞山前白鹭飞", "桃花流水鳜鱼肥", "青箬笠，绿蓑衣", "斜风细雨不须归"],
    ),
    (
        "塞下曲",
        "卢纶",
        "kb34 四下",
        "cp lhj mzh zs",
        ["月黑雁飞高", "单于夜遁逃", "欲将轻骑逐", "大雪满弓刀"],
    ),
    (
        "望洞庭",
        "刘禹锡",
        "kb35 三上",
        "cp lhj mzh zs",
        ["湖光秋月两相和", "潭面无风镜未磨", "遥望洞庭山水翠", "白银盘里一青螺"],
    ),
    (
        "浪淘沙",
        "刘禹锡",
        "kb36",
        "cp lhj mzh zs",
        ["九曲黄河万里沙", "浪淘风簸自天涯", "如今直上银河去", "同到牵牛织女家"],
    ),
    (
        "赋得古原草送别",
        "白居易",
        "kb37 二下",
        "cp lhj",
        [
            "离离原上草",
            "一岁一枯荣",
            "野火烧不尽",
            "春风吹又生",
            "远芳侵古道",
            "晴翠接荒城",
            "又送王孙去",
            "萋萋满别情",
        ],
    ),
    (
        "池上",
        "白居易",
        "kb38 一下",
        "cp lhj mzh zs",
        ["小娃撑小艇", "偷采白莲回", "不解藏踪迹", "浮萍一道开"],
    ),
    (
        "忆江南",
        "白居易",
        "kb39 三下",
        "lhj mzh zs; chinese-poetry has another edition",
        ["江南好，风景旧曾谙", "日出江花红胜火", "春来江水绿如蓝", "能不忆江南"],
    ),
    (
        "咏鹅",
        "骆宾王",
        "kb4 一上",
        "cp lhj mzh zs",
        ["鹅，鹅，鹅，曲项向天歌", "白毛浮绿水", "红掌拨清波"],
    ),
    (
        "小儿垂钓",
        "胡令能",
        "kb40 二上",
        "lhj mzh zs",
        ["蓬头稚子学垂纶", "侧坐莓苔草映身", "路人借问遥招手", "怕得鱼惊不应人"],
    ),
    (
        "悯农",
        "李绅",
        "kb41 一上",
        "cp lhj zs",
        ["锄禾日当午", "汗滴禾下土", "谁知盘中餐", "粒粒皆辛苦"],
    ),
    (
        "悯农",
        "李绅",
        "kb42",
        "lhj mzh; chinese-poetry has another edition",
        ["春种一粒粟", "秋收万颗子", "四海无闲田", "农夫犹饿死"],
    ),
    (
        "江雪",
        "柳宗元",
        "kb43 二上",
        "lhj mzh zs; chinese-poetry has another edition",
        ["千山鸟飞绝", "万径人踪灭", "孤舟蓑笠翁", "独钓寒江雪"],
    ),
    (
        "寻隐者不遇",
        "贾岛",
        "kb44 一下",
        "cp lhj mzh zs",
        ["松下问童子", "言师采药去", "只在此山中", "云深不知处"],
    ),
    (
        "山行",
        "杜牧",
        "kb45 三上",
        "cp lhj mzh zs",
        ["远上寒山石径斜", "白云生处有人家", "停车坐爱枫林晚", "霜叶红于二月花"],
    ),
    (
        "清明",
        "杜牧",
        "kb46 三下",
        "lhj mzh zs",
        ["清明时节雨纷纷", "路上行人欲断魂", "借问酒家何处有", "牧童遥指杏花村"],
    ),
    (
        "江南春",
        "杜牧",
        "kb47",
        "lhj mzh zs; chinese-poetry has another edition",
        ["千里莺啼绿映红", "水村山郭酒旗风", "南朝四百八十寺", "多少楼台烟雨中"],
    ),
    (
        "蜂",
        "罗隐",
        "kb48 四下",
        "cp lhj mzh zs",
        ["不论平地与山尖", "无限风光尽被占", "采得百花成蜜后", "为谁辛苦为谁甜"],
    ),
    (
        "江上渔者",
        "范仲淹",
        "kb49",
        "lhj mzh zs",
        ["江上往来人", "但爱鲈鱼美", "君看一叶舟", "出没风波里"],
    ),
    (
        "风",
        "李峤",
        "kb5 一上",
        "cp lhj mzh zs",
        ["解落三秋叶", "能开二月花", "过江千尺浪", "入竹万竿斜"],
    ),
    (
        "元日",
        "王安石",
        "kb50 三下",
        "lhj mzh zs",
        ["爆竹声中一岁除", "春风送暖入屠苏", "千门万户曈曈日", "总把新桃换旧符"],
    ),
    (
        "泊船瓜洲",
        "王安石",
        "kb51",
        "lhj mzh zs",
        ["京口瓜洲一水间", "钟山只隔数重山", "春风又绿江南岸", "明月何时照我还"],
    ),
    (
        "书湖阴先生壁",
        "王安石",
        "kb52",
        "lhj zs",
        ["茅檐长扫净无苔", "花木成畦手自栽", "一水护田将绿绕", "两山排闼送青来"],
    ),
    (
        "六月二十七日望湖楼醉书",
        "苏轼",
        "kb53",
        "lhj mzh zs",
        ["黑云翻墨未遮山", "白雨跳珠乱入船", "卷地风来忽吹散", "望湖楼下水如天"],
    ),
    (
        "饮湖上初晴后雨",
        "苏轼",
        "kb54 三上",
        "lhj mzh zs",
        ["水光潋滟晴方好", "山色空蒙雨亦奇", "欲把西湖比西子", "淡妆浓抹总相宜"],
    ),
    (
        "惠崇春江晚景",
        "苏轼",
        "kb55 三下",
        "lhj mzh zs",
        ["竹外桃花三两枝", "春江水暖鸭先知", "蒌蒿满地芦芽短", "正是河豚欲上时"],
    ),
    (
        "题西林壁",
        "苏轼",
        "kb56 四上",
        "lhj mzh zs",
        ["横看成岭侧成峰", "远近高低各不同", "不识庐山真面目", "只缘身在此山中"],
    ),
    (
        "夏日绝句",
        "李清照",
        "kb57 四上",
        "lhj mzh zs",
        ["生当作人杰", "死亦为鬼雄", "至今思项羽", "不肯过江东"],
    ),
    (
        "三衢道中",
        "曾几",
        "kb58 三下",
        "lhj mzh zs",
        ["梅子黄时日日晴", "小溪泛尽却山行", "绿阴不减来时路", "添得黄鹂四五声"],
    ),
    (
        "示儿",
        "陆游",
        "kb59",
        "lhj mzh zs",
        ["死去元知万事空", "但悲不见九州同", "王师北定中原日", "家祭无忘告乃翁"],
    ),
    (
        "咏柳",
        "贺知章",
        "kb6 二下",
        "cp lhj mzh zs",
        ["碧玉妆成一树高", "万条垂下绿丝绦", "不知细叶谁裁出", "二月春风似剪刀"],
    ),
    (
        "秋夜将晓出篱门迎凉有感",
        "陆游",
        "kb60",
        "lhj mzh zs",
        ["三万里河东入海", "五千仞岳上摩天", "遗民泪尽胡尘里", "南望王师又一年"],
    ),
    (
        "四时田园杂兴",
        "范成大",
        "kb61",
        "lhj zs",
        ["昼出耘田夜绩麻", "村庄儿女各当家", "童孙未解供耕织", "也傍桑阴学种瓜"],
    ),
    (
        "四时田园杂兴",
        "范成大",
        "kb62 四下",
        "lhj mzh zs",
        ["梅子金黄杏子肥", "麦花雪白菜花稀", "日长篱落无人过", "惟有蜻蜓蛱蝶飞"],
    ),
    (
        "小池",
        "杨万里",
        "kb63 一下",
        "lhj mzh zs",
        ["泉眼无声惜细流", "树阴照水爱晴柔", "小荷才露尖尖角", "早有蜻蜓立上头"],
    ),
    (
        "晓出净慈寺送林子方",
        "杨万里",
        "kb64 二下",
        "lhj mzh zs",
        ["毕竟西湖六月中", "风光不与四时同", "接天莲叶无穷碧", "映日荷花别样红"],
    ),
    (
        "春日",
        "朱熹",
        "kb65",
        "lhj mzh zs",
        ["胜日寻芳泗水滨", "无边光景一时新", "等闲识得东风面", "万紫千红总是春"],
    ),
    (
        "观书有感",
        "朱熹",
        "kb66",
        "mzh zs",
        ["半亩方塘一鉴开", "天光云影共徘徊", "问渠那得清如许", "为有源头活水来"],
    ),
    (
        "题临安邸",
        "林升",
        "kb67",
        "lhj mzh zs",
        ["山外青山楼外楼", "西湖歌舞几时休", "暖风熏得游人醉", "直把杭州作汴州"],
    ),
    (
        "游园不值",
        "叶绍翁",
        "kb68",
        "lhj zs",
        ["应怜屐齿印苍苔", "小扣柴扉久不开", "春色满园关不住", "一枝红杏出墙来"],
    ),
    (
        "乡村四月",
        "翁卷",
        "kb69",
        "lhj mzh zs",
        ["绿遍山原白满川", "子规声里雨如烟", "乡村四月闲人少", "才了蚕桑又插田"],
    ),
    (
        "回乡偶书",
        "贺知章",
        "kb7",
        "lhj mzh zs; chinese-poetry has another edition",
        ["少小离家老大回", "乡音无改鬓毛衰", "儿童相见不相识", "笑问客从何处来"],
    ),
    (
        "墨梅",
        "王冕",
        "kb70 四下",
        "lhj zs",
        ["我家洗砚池头树", "朵朵花开淡墨痕", "不要人夸好颜色", "只留清气满乾坤"],
    ),
    (
        "石灰吟",
        "于谦",
        "kb71",
        "lhj mzh zs",
        ["千锤万凿出深山", "烈火焚烧若等闲", "粉骨碎身浑不怕", "要留清白在人间"],
    ),
    (
        "竹石",
        "郑燮",
        "kb72",
        "lhj mzh zs",
        ["咬定青山不放松", "立根原在破岩中", "千磨万击还坚劲", "任尔东西南北风"],
    ),
    (
        "所见",
        "袁枚",
        "kb73 三上",
        "lhj mzh zs",
        ["牧童骑黄牛", "歌声振林樾", "意欲捕鸣蝉", "忽然闭口立"],
    ),
    (
        "村居",
        "高鼎",
        "kb74 二下",
        "lhj mzh zs",
        ["草长莺飞二月天", "拂堤杨柳醉春烟", "儿童散学归来早", "忙趁东风放纸鸢"],
    ),
    (
        "己亥杂诗",
        "龚自珍",
        "kb75",
        "mzh; zhishangshici writes 人材",
        ["九州生气恃风雷", "万马齐喑究可哀", "我劝天公重抖擞", "不拘一格降人才"],
    ),
    (
        "凉州词",
        "王之涣",
        "kb8",
        "mzh zs; chinese-poetry has another edition",
        ["黄河远上白云间", "一片孤城万仞山", "羌笛何须怨杨柳", "春风不度玉门关"],
    ),
    (
        "登鹳雀楼",
        "王之涣",
        "kb9 二上",
        "cp lhj mzh zs",
        ["白日依山尽", "黄河入海流", "欲穷千里目", "更上一层楼"],
    ),
    ("画", "", "一上", "lhj zs", ["远看山有色", "近听水无声", "春去花还在", "人来鸟不惊"]),
    (
        "夜书所见",
        "叶绍翁",
        "三上",
        "lhj mzh zs",
        ["萧萧梧叶送寒声", "江上秋风动客情", "知有儿童挑促织", "夜深篱落一灯明"],
    ),
    (
        "赠刘景文",
        "苏轼",
        "三上",
        "lhj mzh zs",
        ["荷尽已无擎雨盖", "菊残犹有傲霜枝", "一年好景君须记", "最是橙黄橘绿时"],
    ),
    (
        "采莲曲",
        "王昌龄",
        "三上",
        "cp zs",
        ["荷叶罗裙一色裁", "芙蓉向脸两边开", "乱入池中看不见", "闻歌始觉有人来"],
    ),
    (
        "大林寺桃花",
        "白居易",
        "三下",
        "cp zs",
        ["人间四月芳菲尽", "山寺桃花始盛开", "长恨春归无觅处", "不知转入此中来"],
    ),
    (
        "夜宿山寺",
        "李白",
        "二上",
        "lhj mzh zs",
        ["危楼高百尺", "手可摘星辰", "不敢高声语", "恐惊天上人"],
    ),
    ("梅花", "王安石", "二上", "mzh zs", ["墙角数枝梅", "凌寒独自开", "遥知不是雪", "为有暗香来"]),
    (
        "舟夜书所见",
        "查慎行",
        "二下",
        "zs; the punctuation is written from memory",
        ["月黑见渔灯", "孤光一点萤", "微微风簇浪", "散作满河星"],
    ),
    (
        "嫦娥",
        "李商隐",
        "四上",
        "lhj mzh zs; chinese-poetry has another edition",
        ["云母屏风烛影深", "长河渐落晓星沉", "嫦娥应悔偷灵药", "碧海青天夜夜心"],
    ),
    (
        "暮江吟",
        "白居易",
        "四上",
        "cp lhj mzh zs",
        ["一道残阳铺水中", "半江瑟瑟半江红", "可怜九月初三夜", "露似真珠月似弓"],
    ),
    (
        "雪梅",
        "卢钺",
        "四上",
        "lhj zs",
        ["梅雪争春未肯降", "骚人阁笔费评章", "梅须逊雪三分白", "雪却输梅一段香"],
    ),
    (
        "卜算子·咏梅",
        "毛泽东",
        "四下",
        "lhj zs",
        [
            "风雨送春归",
            "飞雪迎春到",
            "已是悬崖百丈冰",
            "犹有花枝俏",
            "俏也不争春",
            "只把春来报",
            "待到山花烂漫时",
            "她在丛中笑",
        ],
    ),
    (
        "宿新市徐公店",
        "杨万里",
        "四下",
        "lhj mzh zs",
        ["篱落疏疏一径深", "树头新绿未成阴", "儿童急走追黄蝶", "飞入菜花无处寻"],
    ),
    (
        "清平乐·村居",
        "辛弃疾",
        "四下",
        "lhj mzh zs",
        [
            "茅檐低小",
            "溪上青青草",
            "醉里吴音相媚好",
            "白发谁家翁媪",
            "大儿锄豆溪东",
            "中儿正织鸡笼",
            "最喜小儿亡赖",
            "溪头卧剥莲蓬",
        ],
    ),
    (
        "独坐敬亭山",
        "李白",
        "四下",
        "cp mzh zs",
        ["众鸟高飞尽", "孤云独去闲", "相看两不厌", "只有敬亭山"],
    ),
]

SHELF_EASY = (
    "一心一意 三心二意 五颜六色 七上八下 九牛一毛 十全十美 半信半疑 东张西望 南辕北辙 南来北往 "
    "前因后果 左顾右盼 大惊小怪 大同小异 天南地北 出生入死 有名无实 有气无力 冷嘲热讽 冷言冷语 "
    "活蹦乱跳 胡言乱语 胡思乱想 自言自语 自由自在 无忧无虑 无边无际 无影无踪 无缘无故 若隐若现 "
    "人山人海 车水马龙 川流不息 熙熙攘攘 兴高采烈 欢天喜地 喜出望外 眉开眼笑 笑逐颜开 捧腹大笑 "
    "哭笑不得 泪流满面 垂头丧气 无精打采 灰心丧气 心花怒放 心旷神怡 兴致勃勃 津津有味 津津乐道 "
    "妙趣横生 其乐无穷 乐在其中 乐不可支 手舞足蹈 昂首挺胸 大摇大摆 大步流星 健步如飞 风驰电掣 "
    "一日千里 争分夺秒 分秒必争 迫不及待 心急如焚 迫在眉睫 火烧眉毛 十万火急 千钧一发 危在旦夕 "
    "岌岌可危 化险为夷 转危为安 安然无恙 一路平安 一帆风顺 马到成功 旗开得胜 百战百胜 战无不胜 "
    "攻无不克 势如破竹 一鼓作气 再接再厉 坚持不懈 持之以恒 锲而不舍 坚韧不拔 百折不挠 勇往直前 "
    "奋不顾身 舍己为人 见义勇为 拔刀相助 助人为乐 乐善好施 雪中送炭 锦上添花 画蛇添足 画龙点睛 "
    "掩耳盗铃 守株待兔 刻舟求剑 拔苗助长 亡羊补牢 塞翁失马 井底之蛙 狐假虎威 画饼充饥 望梅止渴 "
    "叶公好龙 愚公移山 精卫填海 夸父逐日 八仙过海 滥竽充数 自相矛盾 杞人忧天 买椟还珠 邯郸学步 "
    "东施效颦 对牛弹琴 螳臂当车 鹬蚌相争 渔翁得利 殃及池鱼 唇亡齿寒 青出于蓝 后来居上 名不虚传 "
    "名副其实 举世闻名 大名鼎鼎 赫赫有名 家喻户晓 脍炙人口 深入人心 理所当然 天经地义 理直气壮 "
    "姗姗来迟 风尘仆仆 风和日丽 春暖花开 鸟语花香 花红柳绿 桃红柳绿 古木参天 郁郁葱葱 枝繁叶茂 "
    "百花齐放 莺歌燕舞 万紫千红 姹紫嫣红 五光十色 光彩夺目 亭亭玉立 婀娜多姿 千姿百态 千奇百怪 "
    "奇形怪状 千变万化 变幻莫测 瞬息万变 日新月异 焕然一新 翻天覆地 天翻地覆 沧海桑田 面目全非 "
    "改头换面 脱胎换骨 高耸入云 巍然屹立 稳如泰山 坚如磐石 固若金汤 铜墙铁壁 坚不可摧 牢不可破 "
    "根深蒂固 盘根错节 错综复杂 千头万绪 一目了然 一清二楚 明明白白 一目十行 过目不忘 博学多才 "
    "才高八斗 学富五车 出口成章 栩栩如生 惟妙惟肖 活灵活现 跃然纸上 入木三分 力透纸背 龙飞凤舞 "
    "笔走龙蛇 行云流水 一气呵成 一挥而就 妙手回春 巧夺天工 鬼斧神工 独具匠心 别出心裁 独一无二 "
    "独树一帜 与众不同 别具一格 推陈出新 万无一失 十拿九稳 胸有成竹 心中有数 如鱼得水 如虎添翼 "
    "点石成金 事半功倍 事倍功半 徒劳无功 一事无成 一无所获 一无所知 一无所有 两手空空 空空如也 "
    "一贫如洗 家徒四壁 粗茶淡饭 节衣缩食 省吃俭用 吃苦耐劳 任劳任怨 埋头苦干 兢兢业业 尽心尽力 "
    "全力以赴 全心全意 齐心协力 同心协力 同舟共济 患难与共 肝胆相照 情同手足 亲密无间 形影不离 "
    "志同道合 众志成城 万众一心 集思广益 各抒己见 畅所欲言 大显身手 略胜一筹 棋逢对手 不相上下 "
    "平分秋色 并驾齐驱 齐头并进 你追我赶 争先恐后 奋起直追 迎头赶上 心安理得 问心无愧 光明磊落 "
    "堂堂正正 正大光明 光明正大 大公无私 公而忘私 先人后己 拾金不昧 路不拾遗 夜不闭户 两袖清风 "
    "一尘不染 一清二白 冰清玉洁 明察秋毫 火眼金睛 洞若观火 了如指掌 侃侃而谈 滔滔不绝 口若悬河 "
    "妙语连珠 对答如流 能说会道 能言善辩 巧舌如簧 花言巧语 甜言蜜语 语重心长 苦口婆心 循循善诱 "
    "诲人不倦 因材施教 温故知新 循序渐进 举一反三 触类旁通 融会贯通 豁然开朗 恍然大悟 茅塞顿开 "
    "如梦初醒 大彻大悟 心领神会 心照不宣 不言而喻 安居乐业 国泰民安 风调雨顺 五谷丰登 六畜兴旺 "
    "丰衣足食 安家落户 安身立命 成家立业 安分守己 循规蹈矩 按部就班 有条不紊 井井有条 井然有序 "
    "云开雾散 云消雾散 雨过天晴 拨云见日 重见天日 风平浪静 波光粼粼 波涛汹涌 惊涛骇浪 波澜壮阔 "
    "汹涌澎湃 一泻千里 气势磅礴 排山倒海 天崩地裂 山崩地裂 地动山摇 惊天动地 一鸣惊人 一飞冲天 "
    "脱颖而出 崭露头角 初出茅庐 初露锋芒 大展宏图 鹏程万里 如日中天 蒸蒸日上 欣欣向荣 生机勃勃 "
    "朝气蓬勃 生龙活虎 龙腾虎跃 春意盎然 春色满园 满园春色 一望无际 一望无垠 一马当先 万马奔腾 "
    "龙马精神 老马识途 走马观花 盲人摸象 黄雀在后 鹤立鸡群 闻鸡起舞 呆若木鸡 鸡飞狗跳 鸡犬不宁 "
    "鸡毛蒜皮 鼠目寸光 胆小如鼠 贼眉鼠眼 牛刀小试 虎头蛇尾 望子成龙 攀龙附凤 群龙无首 兔死狐悲 "
    "狡兔三窟 动如脱兔 惊弓之鸟 一石二鸟 笨鸟先飞 沉鱼落雁 闭月羞花 倾国倾城 国色天香 花容月貌 "
    "眉清目秀 风度翩翩 相貌堂堂 落落大方 不修边幅 面黄肌瘦 骨瘦如柴 虎背熊腰 身强力壮 弱不禁风 "
    "面红耳赤 目瞪口呆 目不转睛 全神贯注 聚精会神 专心致志 心不在焉 交头接耳 窃窃私语 高谈阔论 "
    "夸夸其谈 自吹自擂 妄自菲薄 自高自大 自以为是 目中无人 目空一切 不可一世 趾高气扬 得意洋洋 "
    "洋洋得意 得意忘形 忘乎所以 骄兵必败 虚怀若谷 谦虚谨慎 不耻下问 不骄不躁 戒骄戒躁 "
)

SHELF_KNOWN = (
    "坚定不移 随时随地 丰富多彩 余波未平 实事求是 一如既往 众所周知 一年一度 因地制宜 千方百计 "
    "息息相关 层出不穷 引人注目 当务之急 来之不易 下落不明 源源不断 络绎不绝 弄虚作假 不可思议 "
    "不正之风 小心翼翼 长治久安 不折不扣 后顾之忧 力所能及 供不应求 显而易见 成千上万 大街小巷 "
    "可想而知 得天独厚 一见钟情 艰苦奋斗 不约而同 紧锣密鼓 五花八门 一应俱全 应运而生 触目惊心 "
    "屡见不鲜 无独有偶 行之有效 不知不觉 大势所趋 千家万户 心有余悸 不得而知 前所未有 雪上加霜 "
    "此起彼伏 脚踏实地 意想不到 无可厚非 源远流长 不遗余力 讨价还价 深恶痛绝 三位一体 截然不同 "
    "记忆犹新 喜闻乐见 取而代之 莫名其妙 名列前茅 排忧解难 各式各样 任重道远 奋发有为 举足轻重 "
    "比比皆是 卓有成效 落地生根 势在必行 史无前例 耳熟能详 由来已久 一模一样 厉行节约 恶性循环 "
    "举世瞩目 足不出户 非同寻常 挨家挨户 不翼而飞 参差不齐 水涨船高 沸沸扬扬 先发制人 轩然大波 "
    "土生土长 出人意料 统筹兼顾 明察暗访 刻不容缓 融为一体 以身作则 潜移默化 风口浪尖 归根结底 "
    "发扬光大 旗帜鲜明 可见一斑 一视同仁 相辅相成 淋漓尽致 耳目一新 不了了之 热火朝天 有目共睹 "
    "久而久之 视而不见 自强不息 继往开来 赞不绝口 义不容辞 一举一动 尽如人意 有所作为 对症下药 "
    "出谋划策 四面八方 首当其冲 马不停蹄 不以为然 必由之路 所作所为 人满为患 身体力行 精益求精 "
    "大吃一惊 竭尽全力 拭目以待 无家可归 铺张浪费 不知所措 座无虚席 可乘之机 琳琅满目 卷土重来 "
    "铺天盖地 在所难免 燃眉之急 不绝于耳 立竿见影 议论纷纷 与日俱增 衣食住行 急功近利 博大精深 "
    "大有可为 轰轰烈烈 惊心动魄 不亦乐乎 何去何从 独立自主 相得益彰 取信于民 耐人寻味 别开生面 "
    "水泄不通 接二连三 无能为力 难以为继 感同身受 不知去向 背道而驰 难以置信 掉以轻心 习以为常 "
    "漏洞百出 出乎意料 一脉相承 当之无愧 肆无忌惮 寥寥无几 顺藤摸瓜 欢聚一堂 直言不讳 义无反顾 "
    "力不从心 遍地开花 慕名而来 家常便饭 措手不及 一席之地 得不偿失 深入浅出 自始至终 捉襟见肘 "
    "拒之门外 望而却步 默默无闻 顺理成章 难能可贵 来龙去脉 不谋而合 如出一辙 提心吊胆 别有用心 "
    "雨后春笋 泣不成声 无人问津 应有尽有 引以为戒 异军突起 无可奈何 归根到底 品学兼优 司空见惯 "
    "推波助澜 微乎其微 相提并论 束手无策 信以为真 死灰复燃 苦不堪言 蛮不讲理 自力更生 有的放矢 "
    "严阵以待 建功立业 溃不成军 国计民生 年事已高 绿水青山 半壁江山 求同存异 蛛丝马迹 鱼龙混杂 "
    "扑朔迷离 一技之长 大江南北 屈指可数 交相辉映 公之于众 一拍即合 一丝不苟 相依为命 微不足道 "
    "大有作为 令人瞩目 迎刃而解 从天而降 不合时宜 现身说法 新陈代谢 声势浩大 高高在上 合情合理 "
    "量力而行 不切实际 针锋相对 责无旁贷 高瞻远瞩 千千万万 明目张胆 连锁反应 适得其反 摇身一变 "
    "跃跃欲试 承前启后 杯水车薪 一网打尽 开花结果 慷慨解囊 素不相识 长此以往 无可争辩 格格不入 "
    "蔚然成风 昏迷不醒 金字招牌 大相径庭 堂而皇之 如数家珍 浓墨重彩 大刀阔斧 惊慌失措 所剩无几 "
    "一波三折 形迹可疑 炙手可热 身临其境 二话不说 流连忘返 热泪盈眶 销声匿迹 一以贯之 置之不理 "
    "轻而易举 人来人往 青山绿水 一筹莫展 各执一词 绞尽脑汁 首屈一指 水到渠成 物美价廉 各自为政 "
    "德才兼备 乐此不疲 方兴未艾 无动于衷 畅通无阻 无济于事 情不自禁 不足为奇 忍无可忍 不省人事 "
    "分门别类 热情洋溢 大张旗鼓 防不胜防 惊魂未定 蒙混过关 错落有致 一点一滴 入不敷出 我行我素 "
    "深思熟虑 无微不至 溢于言表 同心同德 无所适从 变本加厉 雄心勃勃 以点带面 学以致用 五湖四海 "
    "审时度势 不择手段 大起大落 不厌其烦 一针见血 四通八达 不可开交 悬而未决 一言不发 蜂拥而至 "
    "扬长而去 水落石出 大开眼界 载歌载舞 子虚乌有 历历在目 风云变幻 公正廉洁 茁壮成长 千丝万缕 "
    "轻描淡写 不解之缘 有意无意 顾名思义 有声有色 流离失所 诸如此类 救死扶伤 梦寐以求 信誓旦旦 "
    "不计其数 缺一不可 真心实意 不辱使命 狂风暴雨 日复一日 白发苍苍 山清水秀 随心所欲 浩浩荡荡 "
    "不堪设想 叹为观止 不由自主 天下第一 如愿以偿 取长补短 所见所闻 一言一行 既得利益 呼之欲出 "
    "一厢情愿 黄金时代 无与伦比 无中生有 轰动一时 街头巷尾 掷地有声 念念不忘 偷工减料 据为己有 "
    "刮目相看 三三两两 雷厉风行 风雨无阻 江郎才尽 货真价实 三令五申 和睦相处 感慨万千 因人而异 "
    "一纸空文 双管齐下 脱口而出 曾几何时 心甘情愿 一朝一夕 有利可图 证据确凿 古色古香 刻骨铭心 "
    "开门见山 艰苦卓绝 承上启下 振奋人心 风起云涌 乱七八糟 浑身解数 一意孤行 大有人在 年复一年 "
    "水土不服 绝无仅有 奄奄一息 生生不息 从头到尾 迫不得已 公平合理 独善其身 恰到好处 一触即发 "
    "说三道四 不胜枚举 意味深长 聪明才智 生死存亡 蠢蠢欲动 摇摇欲坠 世外桃源 添砖加瓦 相差无几 "
    "来势汹汹 有朝一日 疑难杂症 指日可待 每况愈下 精打细算 真知灼见 遥遥无期 代代相传 好景不长 "
)

SHELF_MORE = (
    "见怪不怪 一劳永逸 目不暇接 热气腾腾 无所事事 甚嚣尘上 时不我待 打成一片 一成不变 怀恨在心 "
    "总而言之 支支吾吾 艰苦创业 不务正业 身无分文 治病救人 丰功伟绩 他山之石 避重就轻 急转直下 "
    "一举两得 恼羞成怒 天壤之别 千篇一律 寸步难行 嘘寒问暖 不失时机 直截了当 白手起家 人去楼空 "
    "长途跋涉 有说有笑 严于律己 群策群力 前车之鉴 一拥而上 痛定思痛 始终如一 数不胜数 啼笑皆非 "
    "不闻不问 自给自足 有生之年 打草惊蛇 守望相助 鼓舞人心 三五成群 赏心悦目 夜以继日 爱不释手 "
    "手足无措 一分为二 不可多得 口口相传 只争朝夕 气喘吁吁 不甘示弱 意气风发 摩拳擦掌 喜怒哀乐 "
    "千差万别 酸甜苦辣 真相大白 早出晚归 繁荣昌盛 异口同声 喜气洋洋 大是大非 自食其力 言传身教 "
    "见缝插针 平易近人 古今中外 怨声载道 人声鼎沸 千里迢迢 整装待发 得心应手 守土有责 不可磨灭 "
    "永无止境 犹豫不决 袖手旁观 游刃有余 始终不渝 发家致富 耿耿于怀 油然而生 害群之马 权宜之计 "
    "背井离乡 支离破碎 皆大欢喜 合二为一 风吹草动 依依不舍 秋高气爽 挺身而出 掩人耳目 实至名归 "
    "事与愿违 名目繁多 忍气吞声 天伦之乐 千载难逢 堆积如山 追根溯源 精神抖擞 人心惶惶 朝夕相处 "
    "当仁不让 不依不饶 设身处地 名胜古迹 焦头烂额 日积月累 旷日持久 忍俊不禁 成群结队 接连不断 "
    "无稽之谈 居安思危 手忙脚乱 轻重缓急 应接不暇 矢志不渝 触手可及 发人深省 异曲同工 左邻右舍 "
    "养家糊口 众矢之的 心平气和 繁荣富强 哗众取宠 纵横交错 空穴来风 叫苦不迭 因势利导 德高望重 "
    "舆论哗然 有恃无恐 息事宁人 日日夜夜 荡然无存 欢欣鼓舞 艰难险阻 险象环生 数一数二 切身体会 "
    "以假乱真 风风雨雨 天寒地冻 令行禁止 重蹈覆辙 无时无刻 炎黄子孙 将心比心 大手大脚 一览无余 "
    "为所欲为 名正言顺 纸上谈兵 夜深人静 美不胜收 善始善终 意料之外 斩钉截铁 风云人物 防微杜渐 "
    "举手之劳 拍手称快 小心谨慎 海纳百川 来历不明 七嘴八舌 本末倒置 不顾一切 混淆视听 热血沸腾 "
    "左右为难 如履薄冰 先天不足 解疑释惑 不速之客 心服口服 东拼西凑 一落千丈 原原本本 火上浇油 "
    "就事论事 没完没了 劳民伤财 危言耸听 天马行空 煞费苦心 自欺欺人 讳莫如深 断章取义 进退两难 "
    "改过自新 一口咬定 急于求成 严惩不贷 疲惫不堪 一家老小 浑水摸鱼 不容置疑 孜孜不倦 长久之计 "
    "千辛万苦 指手画脚 灭顶之灾 如影随形 无所作为 茶余饭后 痛哭流涕 步调一致 蒙在鼓里 屡教不改 "
    "歪风邪气 失之交臂 漫天要价 平心而论 不在话下 担惊受怕 约定俗成 果不其然 正本清源 不负众望 "
    "不可逾越 靠天吃饭 语焉不详 悲痛欲绝 前赴后继 翻山越岭 临危受命 不拘一格 有机可乘 漫山遍野 "
    "赞叹不已 而立之年 不假思索 不屈不挠 礼尚往来 条条框框 灵机一动 引人入胜 若无其事 熟视无睹 "
    "骇人听闻 趋利避害 供过于求 交口称赞 精力充沛 冠冕堂皇 老生常谈 彻头彻尾 风雨同舟 游手好闲 "
    "心灰意冷 耸人听闻 网开一面 精兵强将 电闪雷鸣 星罗棋布 谈何容易 三缄其口 混为一谈 不能自拔 "
    "多才多艺 不欢而散 腾空而起 不动声色 稳扎稳打 似曾相识 开诚布公 可歌可泣 釜底抽薪 口口声声 "
    "一门心思 不一而足 文山会海 顾全大局 能上能下 胆战心惊 起死回生 死里逃生 平安无事 厚积薄发 "
    "无理取闹 当机立断 八方支援 深情厚谊 名存实亡 如释重负 雷打不动 与世隔绝 门可罗雀 将信将疑 "
    "勤勤恳恳 柴米油盐 半途而废 无计可施 轻装上阵 一塌糊涂 震撼人心 不时之需 自告奋勇 东山再起 "
    "轻车简从 通力合作 石沉大海 隐姓埋名 愤愤不平 冰天雪地 后起之秀 谨言慎行 时过境迁 必争之地 "
    "唯利是图 居高临下 事无巨细 无孔不入 势不可挡 烟消云散 席地而坐 不进则退 身先士卒 一概而论 "
    "敷衍了事 高枕无忧 巧立名目 万不得已 震耳欲聋 今非昔比 拉帮结派 千呼万唤 各取所需 遥遥领先 "
    "先入为主 横七竖八 痛心疾首 千军万马 可有可无 化整为零 阳奉阴违 沉默寡言 顺手牵羊 渐入佳境 "
    "听之任之 以防万一 情有可原 尽力而为 投机取巧 小题大做 约法三章 不屑一顾 自圆其说 人尽其才 "
    "迎来送往 财大气粗 从容应对 随波逐流 肃然起敬 公平交易 束之高阁 因噎废食 另起炉灶 打破常规 "
    "饮食起居 青黄不接 面面俱到 天涯海角 语无伦次 箭在弦上 朗朗上口 舍近求远 置身事外 鞠躬尽瘁 "
    "不寒而栗 明辨是非 避而不谈 头头是道 安营扎寨 前无古人 无可非议 无所不能 筋疲力尽 一来二去 "
    "张灯结彩 一哄而上 不由分说 难以预料 酣畅淋漓 风风火火 冒名顶替 保家卫国 年富力强 不义之财 "
    "事出有因 见死不救 模棱两可 三天两头 没日没夜 见贤思齐 戒备森严 麻痹大意 满载而归 至高无上 "
    "一草一木 扬长避短 同甘共苦 孜孜以求 抱头痛哭 移风易俗 追悔莫及 久负盛名 泛滥成灾 横冲直撞 "
    "沾沾自喜 有血有肉 争奇斗艳 大兴土木 老泪纵横 雄心壮志 瞒天过海 相安无事 和而不同 快马加鞭 "
    "人心向背 无关紧要 峰回路转 闻所未闻 手无寸铁 据理力争 不虚此行 漏网之鱼 乘风破浪 有求必应 "
    "挖空心思 暴露无遗 价廉物美 千疮百孔 矢口否认 原封不动 无可比拟 三番五次 登高望远 板上钉钉 "
)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "pen-unified" / "games"
MAX_BYTES = 48 * 1024
RAW = "https://raw.githubusercontent.com"
PROXY = os.environ.get("HTTPS_PROXY") or "http://127.0.0.1:7897"
CJK = re.compile(r"[\u3400-\u9fff]+")
FOUR = re.compile(r"[\u4e00-\u9fff]{4}")
# The characters of what a child's pen should not say, and the idioms read by hand and left out.
BAD = re.compile("[贿赌毒奸淫娼妓贩走私杀戮尸屠刑狱囚贼盗匪劫贪污腐骚屁尿屎粪龊娼婊魅魍魉魈]")
OFF = (
    "滥用职权 敲诈勒索 纸醉金迷 玩忽职守 绳之以法 拳打脚踢 陷入僵局 大打出手 高官厚禄 打击报复"
    "壮士断腕 对簿公堂 惨不忍睹 令人发指 东窗事发 倾家荡产 违法乱纪 大政方针 浴血奋战 破口大骂"
    "债台高筑 破门而入 以身试法 人命关天 负债累累 招摇撞骗 头破血流 廉洁奉公 荷枪实弹 口诛笔伐"
    "束手就擒 丧心病狂 入土为安 同归于尽 穷凶极恶 家破人亡 红白喜事 痛不欲生 囤积居奇 弥留之际"
    "难言之隐 你死我活 遍体鳞伤 狂轰滥炸 为国捐躯 令人作呕 心力衰竭 赤身裸体 不堪入目"
).split()
SHELVES = (("常用", SHELF_EASY), ("较常用", SHELF_KNOWN), ("更多", SHELF_MORE))
CORPORA = ("lhj", "zs", "mzh", "cp")

POEM_SOURCE = (
    "附录1 of 语文课程标准 2011 (kb) and 统编版 to grade 4; each poem names the corpora "
    "that have its text: lhj lhjj111/shici, zs lin1835561-droid/zhishangshici, "
    "mzh MIZHANG08/AncientPoemsPrimary, cp chinese-poetry"
)
IDIOM_SOURCE = (
    "thunlp/THUOCL and pwxcoo/chinese-xinhua both have every idiom; 常用 was picked by hand, "
    "the other shelves follow THUOCL's count"
)
SOUND_SOURCE = "pypinyin: every character alone, no tones"


def cjk(text: str) -> str:
    return "".join(CJK.findall(text))


def common_hanzi() -> str:
    """The first level of GB2312: the 3755 common characters, by their code."""
    out = []
    for code in range(0x4E00, 0xA000):
        try:
            lead = chr(code).encode("gb2312")[0]
        except UnicodeEncodeError:
            continue
        if lead <= 0xD7:
            out.append(chr(code))
    return "".join(out)


COMMON = common_hanzi()


def syllables(line: str) -> list[str]:
    """The pinyin without tones of a line's characters, one a character."""
    return [lazy_pinyin(ch)[0] for ch in cjk(line)]


def ends(word: str) -> tuple[str, str]:
    """The first and the last pinyin of an idiom, read from the whole of it."""
    read = lazy_pinyin(word)
    return read[0], read[-1]


def every_idiom() -> list[str]:
    return [word for _name, shelf in SHELVES for word in shelf.split()]


def worked() -> list[str]:
    """What is wrong with the tables, before anything is written."""
    problems = []
    numbers = sorted(
        int(found[1])
        for poem in POEMS
        for tag in poem[2].split()
        if (found := re.fullmatch(r"kb(\d+)", tag))
    )
    if numbers != list(range(1, 76)):
        problems.append(f"the poems of the appendix are {numbers}, not 1 to 75")
    if len(COMMON) != 3755:
        problems.append(f"GB2312's first level has {len(COMMON)} characters, not 3755")
    for title, _author, _book, source, lines in POEMS:
        if not lines or any(not cjk(line) for line in lines):
            problems.append(f"{title}: a line with no character")
        if not [word for word in re.findall(r"[a-z]+", source) if word in CORPORA]:
            problems.append(f"{title}: no corpus named")
    idioms = every_idiom()
    if odd := [word for word in idioms if not FOUR.fullmatch(word)]:
        problems.append(f"not four characters: {odd}")
    if twice := [word for word, n in Counter(idioms).items() if n > 1]:
        problems.append(f"an idiom twice: {twice}")
    if unsuitable := [
        w for _n, shelf in SHELVES[1:] for w in shelf.split() if BAD.search(w) or w in OFF
    ]:
        problems.append(f"unsuitable: {unsuitable}")
    return problems


def dump(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"


def bake() -> dict[str, str]:
    idioms = [(word, *ends(word)) for word in every_idiom()]
    chars = set(COMMON) | {ch for word, _f, _l in idioms for ch in word}
    for poem in POEMS:
        chars.update(cjk("".join(poem[4])))
    sounds: dict[str, list[str]] = {}
    for ch in sorted(chars):
        sounds.setdefault(lazy_pinyin(ch)[0], []).append(ch)
    poems = [
        {
            "title": poem[0],
            "author": poem[1],
            "book": poem[2],
            "source": poem[3],
            "lines": [[line, " ".join(syllables(line))] for line in poem[4]],
        }
        for poem in POEMS
    ]
    shelves = [
        {"name": name, "idioms": [[word, *ends(word)] for word in shelf.split()]}
        for name, shelf in SHELVES
    ]
    return {
        "poems.json": dump({"v": 1, "source": POEM_SOURCE, "poems": poems}),
        "idioms.json": dump({"v": 1, "source": IDIOM_SOURCE, "shelves": shelves}),
        "pinyin.json": dump({"v": 1, "source": SOUND_SOURCE, "sounds": sounds}),
    }


# ---- --verify: the corpora again, and every line where its source says


def fetch(url: str, cache: Path) -> bytes:
    """A file of a corpus, kept under the cache by a hash of its address."""
    keep = cache / hashlib.sha256(url.encode()).hexdigest()
    if keep.is_file():
        return keep.read_bytes()
    # curl reaches GitHub through this proxy where Python's own TLS does not (2026-12-17),
    # and the proxy is slow: a file is given up only when under 1 KB/s for a minute.
    data = subprocess.run(
        [
            "curl",
            "-sS",
            "-x",
            PROXY,
            "--retry",
            "5",
            "--retry-all-errors",
            "--connect-timeout",
            "20",
            "--speed-limit",
            "1000",
            "--speed-time",
            "60",
            url,
        ],
        capture_output=True,
        check=True,
    ).stdout
    keep.write_bytes(data)
    return data


def text_of(url: str, cache: Path) -> str:
    return fetch(url, cache).decode("utf-8")


def corpus(cache: Path) -> dict[str, list[dict]]:
    """Every corpus as poems: a title, an author and the text, characters only and simplified."""
    import opencc

    simplify = opencc.OpenCC("t2s").convert
    page = text_of(f"{RAW}/lhjj111/shici/master/poems.js", cache)
    lhj = [
        {"title": p["t"], "author": p["a"], "text": "".join(p["lines"])}
        for p in json.loads(page[page.index("[") : page.rindex("]") + 1])
    ]
    zs = []
    folder = f"{RAW}/lin1835561-droid/zhishangshici/master"
    for poem in json.loads(text_of(f"{folder}/catalog.json", cache))["poems"]:
        # The lines are what the page's voices say: the keys of its voice map that are short.
        said = re.compile(r'"([^"]{1,9})":\s*"\./poems/[^"]*/voice/(?:line\d+|v\d+)\.mp3"')
        page = text_of(f"{folder}/poems/{poem['id']}/poem.js", cache)
        lines = said.findall(page)
        zs.append({"title": poem["title"], "author": poem["author"], "text": "".join(lines)})
    mzh = [
        {"title": t, "author": a, "text": c}
        for t, a, c in re.findall(
            r'title:\s*"([^"]*)",\s*author:\s*"([^"]*)",\s*content:\s*"([^"]*)"',
            text_of(f"{RAW}/MIZHANG08/AncientPoemsPrimary/master/data.js", cache),
        )
    ]
    cp = []
    folder = f"{RAW}/chinese-poetry/chinese-poetry/master/{quote('全唐诗')}"
    for n in range(58):
        for poem in json.loads(text_of(f"{folder}/poet.tang.{n * 1000}.json", cache)):
            cp.append(
                {
                    "title": simplify(poem["title"]),
                    "author": simplify(poem["author"]),
                    "text": simplify("".join(poem["paragraphs"])),
                }
            )
    return {"lhj": lhj, "zs": zs, "mzh": mzh, "cp": cp}


def verify(cache: Path) -> list[str]:
    """Whether each poem is in the corpora its source names with this very text, and each idiom
    in both of its corpora."""
    problems = []
    books = corpus(cache)
    for title, _author, _book, source, lines in POEMS:
        key = cjk(lines[0])[:5]
        whole = cjk("".join(lines))
        have = {
            name
            for name, poems in books.items()
            if any(
                cjk(p["text"]).startswith(key) and cjk(p["text"])[: len(whole)] == whole
                for p in poems
            )
        }
        claimed = {word for word in re.findall(r"[a-z]+", source) if word in CORPORA}
        if not have:
            problems.append(f"{title}: no corpus has this text")
        for name in sorted(claimed - have):
            problems.append(f"{title}: {name} has another text")
    counted = {
        line.partition("\t")[0].strip()
        for line in text_of(
            f"{RAW}/thunlp/THUOCL/master/data/THUOCL_chengyu.txt", cache
        ).splitlines()
    }
    dictionary = {
        p["word"]
        for p in json.loads(text_of(f"{RAW}/pwxcoo/chinese-xinhua/master/data/idiom.json", cache))
    }
    for word in every_idiom():
        if word not in counted or word not in dictionary:
            problems.append(f"{word}: not in both idiom corpora")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="fail unless the files are what this bakes"
    )
    parser.add_argument(
        "--verify", action="store_true", help="fetch the corpora and check every line and idiom"
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=Path.home() / ".cache" / "pen-hub" / "bake",
        help="where --verify keeps what it fetches",
    )
    args = parser.parse_args()
    problems = worked()
    if not problems:
        files = bake()
        big = [name for name, text in files.items() if len(text.encode()) > MAX_BYTES]
        problems = [f"{name} is over {MAX_BYTES} bytes" for name in big]
    if not problems and args.verify:
        args.cache.mkdir(parents=True, exist_ok=True)
        problems = verify(args.cache)
    if not problems and args.check:
        problems = [
            f"{OUT / name} is not what this bakes"
            for name, text in files.items()
            if not (OUT / name).is_file() or (OUT / name).read_text(encoding="utf-8") != text
        ]
    for line in problems:
        print(f"FAIL {line}", file=sys.stderr)
    if problems:
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (OUT / name).write_text(text, encoding="utf-8")
        print(f"{OUT / name}: {len(text.encode())} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
