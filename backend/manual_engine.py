"""Manual-aligned business objects and chapter collaboration. No browser-only authorization.

数据访问一律走 ORM：``s`` 是 SQLAlchemy Session，查询用 select()，写入用对象赋值。
"""
import json,re,datetime
from sqlalchemy import delete, func, select, text, update
import db
import report_engine as e
from db import ApprovalFlow, Author, Category, CategoryMigration, Commodity, ConfigEvent, Event, Report, User, Version

def add_columns(s,table,columns):
    db.add_columns(s,table,columns)

def migrate(s):
    db.create_schema()
    add_columns(s,'categories',{'parent_id':'INTEGER','label':"TEXT DEFAULT ''",'sort_order':'INTEGER DEFAULT 0','folder':'INTEGER DEFAULT 0'})
    add_columns(s,'reports',{'metadata':"TEXT DEFAULT ''"})
    add_columns(s,'versions',{'metadata':"TEXT DEFAULT ''"})
    add_columns(s,'authors',{'license':"TEXT DEFAULT ''",'status':'INTEGER DEFAULT 1'})
    if not db.has_flag(s,'manual-v1'):
        for cat in s.execute(select(Category).order_by(Category.id)).scalars().all():
            original=cat.name
            parts=[x.strip() for x in cat.name.split('/') if x.strip()] or [cat.name]
            if len(parts)>3:parts=parts[:2]+['／'.join(parts[2:])]
            parent=None;path=[]
            for label in parts[:-1]:
                path.append(label);name=' / '.join(path)
                row=s.execute(select(Category).where(Category.name==name)).scalars().first()
                if row:
                    parent=row.id;row.folder=1
                else:
                    folder=Category(name=name,config=cat.config,parent_id=parent,label=label,folder=1)
                    s.add(folder);s.flush();parent=folder.id
            cat.parent_id=parent;cat.label=parts[-1]
            if not s.get(CategoryMigration,cat.id):
                s.add(CategoryMigration(category_id=cat.id,original_name=original,parent_id=parent))
        s.flush()
        names=set()
        for (config,) in s.execute(select(Category.config)):
            names.update(json.loads(config).get('commodities',[]))
        for name in sorted(names):
            if not s.execute(select(Commodity.id).where(Commodity.name==name).limit(1)).first():
                s.add(Commodity(name=name))
        if not s.execute(select(Author.id).where(Author.name=='研究中心').limit(1)).first():
            s.add(Author(name='研究中心',types=e.dump(['日报','周报','专题','调研纪要'])))
        db.set_flag(s,'manual-v1')
    seed_commodity_tree(s)

# 品种字典：板块 →（品种, 合约代码, 交易所, 别名）。
# 覆盖上期所（SHFE）、上期能源（INE）、大商所（DCE）、郑商所（CZCE）、
# 广期所（GFEX）、中金所（CFFEX）当前全部挂牌品种；股指、国债是多合约并行的
# 品种，合约代码用斜杠并列，仍按一个品种维护。别名用于指标名自动拆品种。
EXCHANGES = {
    'SHFE': '上期所', 'INE': '上期能源', 'DCE': '大商所',
    'CZCE': '郑商所', 'GFEX': '广期所', 'CFFEX': '中金所',
}

COMMODITY_DICT = {
    '金融衍生品': [
        ('股指', 'IF/IH/IC/IM', 'CFFEX', ['沪深300', '上证50', '中证500', '中证1000', '股指期货']),
        ('国债', 'T/TF/TS/TL', 'CFFEX', ['国债期货', '十年国债', '国开债']),
        ('集运指数', 'EC', 'INE', ['集运欧线', '欧线', 'SCFIS', '集运指数欧线']),
    ],
    '贵金属': [
        ('黄金', 'AU', 'SHFE', ['沪金', '伦敦金', '金价']),
        ('白银', 'AG', 'SHFE', ['沪银', '银价', '伦敦银']),
    ],
    '有色与新能源': [
        ('铜', 'CU', 'SHFE', ['沪铜', '电解铜', '阴极铜', '铜精矿']),
        ('国际铜', 'BC', 'INE', ['国际铜', '保税铜']),
        ('铝', 'AL', 'SHFE', ['沪铝', '电解铝', '铝锭']),
        ('氧化铝', 'AO', 'SHFE', ['氧化铝粉', '氧化铝']),
        ('铸造铝合金', 'AD', 'SHFE', ['铝合金', '铸造铝合金', '铝硅合金']),
        ('锌', 'ZN', 'SHFE', ['沪锌', '锌锭']),
        ('铅', 'PB', 'SHFE', ['沪铅', '铅锭']),
        ('镍', 'NI', 'SHFE', ['沪镍', '电解镍', '镍板', '镍铁']),
        ('锡', 'SN', 'SHFE', ['沪锡', '锡锭']),
        ('工业硅', 'SI', 'GFEX', ['金属硅', '工业硅']),
        ('多晶硅', 'PS', 'GFEX', ['多晶硅', '硅料']),
        ('碳酸锂', 'LC', 'GFEX', ['锂', '电池级碳酸锂', '锂盐']),
    ],
    '黑色建材': [
        ('螺纹钢', 'RB', 'SHFE', ['螺纹', '螺纹钢', '建筑钢材']),
        ('热卷', 'HC', 'SHFE', ['热轧卷板', '热轧板卷', '热轧']),
        ('线材', 'WR', 'SHFE', ['高线', '盘条']),
        ('不锈钢', 'SS', 'SHFE', ['不锈钢', '300系']),
        ('铁矿石', 'I', 'DCE', ['铁矿', '普氏指数', '铁矿石']),
        ('焦煤', 'JM', 'DCE', ['炼焦煤', '主焦煤', '焦煤']),
        ('焦炭', 'J', 'DCE', ['冶金焦', '焦炭']),
        ('硅铁', 'SF', 'CZCE', ['硅铁', '75硅铁']),
        ('锰硅', 'SM', 'CZCE', ['硅锰', '锰硅合金']),
        ('玻璃', 'FG', 'CZCE', ['浮法玻璃', '玻璃']),
        ('纯碱', 'SA', 'CZCE', ['重碱', '轻碱', '纯碱']),
    ],
    '能源化工': [
        ('原油', 'SC', 'INE', ['国际原油', '布伦特', 'WTI', '原油']),
        ('燃料油', 'FU', 'SHFE', ['高硫燃料油', '燃料油']),
        ('低硫燃料油', 'LU', 'INE', ['低硫燃油', '低硫燃料油']),
        ('石油沥青', 'BU', 'SHFE', ['沥青', '石油沥青']),
        ('液化石油气', 'PG', 'DCE', ['LPG', '液化气', '丙烷']),
        ('动力煤', 'ZC', 'CZCE', ['郑煤', '动力煤', '电煤']),
        ('甲醇', 'MA', 'CZCE', ['甲醇', '木精']),
        ('PTA', 'TA', 'CZCE', ['精对苯二甲酸', 'PTA']),
        ('乙二醇', 'EG', 'DCE', ['乙二醇', 'MEG']),
        ('对二甲苯', 'PX', 'CZCE', ['PX', '对二甲苯']),
        ('瓶片', 'PR', 'CZCE', ['聚酯瓶片', '瓶片']),
        ('短纤', 'PF', 'CZCE', ['涤纶短纤', '短纤']),
        ('丙烯', 'PL', 'CZCE', ['丙烯', '丙烷脱氢']),
        ('聚乙烯', 'L', 'DCE', ['塑料', '线性低密度聚乙烯', 'LLDPE']),
        ('PVC', 'V', 'DCE', ['聚氯乙烯', 'PVC', '电石法']),
        ('聚丙烯', 'PP', 'DCE', ['聚丙烯', 'PP', '拉丝']),
        ('苯乙烯', 'EB', 'DCE', ['苯乙烯', 'EB']),
        ('纯苯', 'BZ', 'DCE', ['纯苯', '石油苯']),
        ('烧碱', 'SH', 'CZCE', ['液碱', '片碱', '烧碱']),
        ('尿素', 'UR', 'CZCE', ['尿素', '小颗粒尿素']),
        ('天然橡胶', 'RU', 'SHFE', ['沪胶', '全乳胶', '天然橡胶']),
        ('20号胶', 'NR', 'INE', ['标胶', '20号胶']),
        ('丁二烯橡胶', 'BR', 'SHFE', ['顺丁橡胶', '合成橡胶', '丁二烯橡胶']),
    ],
    '农产品': [
        ('豆一', 'A', 'DCE', ['黄大豆1号', '国产大豆', '豆一']),
        ('豆二', 'B', 'DCE', ['黄大豆2号', '进口大豆', '豆二']),
        ('豆粕', 'M', 'DCE', ['豆粕', '豆粕现货']),
        ('豆油', 'Y', 'DCE', ['豆油', '一级豆油']),
        ('棕榈油', 'P', 'DCE', ['棕榈油', '棕油', '24度棕榈油']),
        ('菜籽油', 'OI', 'CZCE', ['菜油', '四级菜油']),
        ('菜籽粕', 'RM', 'CZCE', ['菜粕', '菜籽粕']),
        ('玉米', 'C', 'DCE', ['玉米', '黄玉米']),
        ('玉米淀粉', 'CS', 'DCE', ['淀粉', '玉米淀粉']),
        ('鸡蛋', 'JD', 'DCE', ['鸡蛋', '蛋价']),
        ('生猪', 'LH', 'DCE', ['生猪', '猪价', '毛猪']),
        ('粳米', 'RR', 'DCE', ['粳米', '大米']),
        ('棉花', 'CF', 'CZCE', ['郑棉', '棉花', '3128B']),
        ('棉纱', 'CY', 'CZCE', ['棉纱', 'C32S']),
        ('白糖', 'SR', 'CZCE', ['郑糖', '食糖', '白糖']),
        ('苹果', 'AP', 'CZCE', ['苹果', '红富士']),
        ('红枣', 'CJ', 'CZCE', ['红枣', '灰枣']),
        ('花生', 'PK', 'CZCE', ['花生', '花生仁']),
        ('早籼稻', 'RI', 'CZCE', ['早稻', '早籼稻']),
        ('强麦', 'WH', 'CZCE', ['强筋小麦', '强麦']),
        ('普麦', 'PM', 'CZCE', ['普通小麦', '普麦']),
        ('纤维板', 'FB', 'DCE', ['纤维板', '中纤板']),
        ('胶合板', 'BB', 'DCE', ['胶合板', '细木工板']),
        ('纸浆', 'SP', 'SHFE', ['木浆', '针叶浆', '阔叶浆']),
        ('胶版印刷纸', 'OP', 'SHFE', ['双胶纸', '胶版纸']),
        ('原木', 'LG', 'DCE', ['原木', '辐射松']),
    ],
}

# 日度策略六个板块引用的品种（v1 迁移用），与《日度策略》正文 01～06 章节一一对应。
# 刻意保持 17 个，不跟随品种字典扩张——报告章节的默认关联是编辑口径，不是全市场清单。
COMMODITY_TREE = {
    '金融衍生品': [('股指', 'IF/IH/IC/IM'), ('国债', 'T/TF/TS/TL')],
    '贵金属': [('黄金', 'AU'), ('白银', 'AG')],
    '有色与新能源': [('铜', 'CU'), ('铝', 'AL'), ('氧化铝', 'AO'), ('镍', 'NI'), ('工业硅', 'SI'), ('多晶硅', 'PS')],
    '黑色建材': [('螺纹钢', 'RB'), ('热卷', 'HC'), ('铁矿石', 'I'), ('焦煤', 'JM'), ('焦炭', 'J'), ('纯碱', 'SA'), ('玻璃', 'FG')],
    '能源化工': [('原油', 'SC'), ('甲醇', 'MA'), ('PVC', 'V')],
    '农产品': [('棕榈油', 'P'), ('豆油', 'Y'), ('菜籽油', 'OI'), ('豆粕', 'M'), ('棉花', 'CF'), ('白糖', 'SR')],
}


def _commodity(s,name):
    return s.execute(select(Commodity).where(Commodity.name==name)).scalars().first()


def seed_commodity_tree(s):
    """把品种库补成「板块 → 期货品种（含合约代码）」，并把日度策略各章节的关联品种对上。幂等。"""
    add_columns(s,'commodities',{'code':"TEXT DEFAULT ''"})
    if not db.has_flag(s,'commodity-tree-v1'):
        sectors = {}
        for sector, items in COMMODITY_TREE.items():
            row = _commodity(s,sector)
            if row:
                row.parent_id=None;row.enabled=1
                sid = row.id
            else:
                node=Commodity(name=sector,parent_id=None,enabled=1)
                s.add(node);s.flush();sid = node.id
            ids = []
            for name, code in items:
                row = _commodity(s,name)
                if row:
                    row.parent_id=sid;row.code=code;row.enabled=1
                    ids.append(row.id)
                else:
                    node=Commodity(name=name,parent_id=sid,code=code,enabled=1)
                    s.add(node);s.flush();ids.append(node.id)
            sectors[sector] = ids
        names = [name for items in COMMODITY_TREE.values() for name, _ in items]
        for cat,cfg in e._daily_categories(s):
            for section in cfg.get('sections', []):
                section['commodity_ids'] = list(sectors[section['title']]) if section.get('title') in sectors else []
            cfg['commodities'] = ['综合'] + names
            cat.config=e.dump(cfg);cat.revision=(cat.revision or 1)+1
            s.add(ConfigEvent(category_id=cat.id,actor='系统升级',config=e.dump({'name':cat.name,'config':cfg,'enabled':True}),revision=cat.revision,at=e.now_utc()))
        db.set_flag(s,'commodity-tree-v1')
    seed_commodity_dict(s)


def seed_commodity_dict(s):
    """把品种库补成完整的行业字典：板块 → 品种（合约代码 + 交易所 + 别名 + 排序）。

    与 v1 的区别：v1 只保证日度策略覆盖的 17 个品种存在，v2 补齐六大交易所当前
    挂牌的全部品种，并给每条记录补上交易所、别名与板块内排序。已有记录只补空
    字段，不覆盖人工改过的名称、代码、板块与启用状态——删掉的品种也不会被复活。
    """
    add_columns(s,'commodities',{'exchange':"TEXT DEFAULT ''",
                                 'aliases':"TEXT DEFAULT ''",
                                 'position':'INTEGER DEFAULT 0'})
    # 合约代码是品种的业务主键：非空即唯一（板块不占编码，用部分索引排除空值）
    s.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ux_commodities_code "
                   "ON commodities(code) WHERE code IS NOT NULL AND code <> ''"))
    if db.has_flag(s,'commodity-dict-v2'):
        return
    for s_index, (sector, items) in enumerate(COMMODITY_DICT.items(), 1):
        row = _commodity(s, sector)
        if row:
            row.parent_id=None;row.position=s_index
            if row.enabled is None:row.enabled=1
            sid = row.id
        else:
            node=Commodity(name=sector,parent_id=None,enabled=1,position=s_index)
            s.add(node);s.flush();sid = node.id
        for i_index, (name, code, exchange, aliases) in enumerate(items, 1):
            row = _commodity(s, name)
            if row:
                if row.parent_id is None:row.parent_id=sid
                if not (row.code or '').strip():row.code=code
                if not (row.exchange or '').strip():row.exchange=exchange
                if not (row.aliases or '').strip():row.aliases=e.dump(aliases)
                row.position=i_index
            else:
                s.add(Commodity(name=name,parent_id=sid,code=code,exchange=exchange,
                                aliases=e.dump(aliases),enabled=1,position=i_index))
                s.flush()
    db.set_flag(s,'commodity-dict-v2')


def add_offset_paper_commodity(s):
    """Backfill OP for installations that already seeded their commodity catalog."""
    flag = 'commodity-shfe-op-v1'
    if db.has_flag(s, flag) or not db.has_flag(s, 'commodity-dict-v2'):
        return
    existing = s.scalar(select(Commodity.id).where(
        (Commodity.code == 'OP') | (Commodity.name == '胶版印刷纸')).limit(1))
    if existing is None:
        pulp = _commodity(s, '纸浆')
        if pulp is None or not pulp.parent_id:
            return
        last = s.scalar(select(func.max(Commodity.position)).where(Commodity.parent_id == pulp.parent_id)) or 0
        s.add(Commodity(name='胶版印刷纸', code='OP', exchange='SHFE', parent_id=pulp.parent_id,
                        enabled=1, position=last + 1, aliases=e.dump(['双胶纸', '胶版纸'])))
    db.set_flag(s, flag)


def tree(s):
    rows=[dict(r._mapping) for r in s.execute(select(Category.id,Category.name,Category.label,Category.parent_id,Category.sort_order,Category.folder,Category.enabled).order_by(Category.sort_order,Category.id))]
    index={r['id']:r for r in rows}
    for r in rows:
        seen=set();p=r;level=0;enabled=True
        while p:
            if p['id'] in seen:raise ValueError('分类存在循环引用')
            seen.add(p['id']);level+=1;enabled=enabled and bool(p['enabled']);p=index.get(p['parent_id'])
        r['depth']=level;r['effective_enabled']=enabled
    return rows

def catalogs(s):
    return {'category_tree':tree(s),'authors':[x.to_dict() for x in s.execute(select(Author).where(func.coalesce(Author.status,1)==1).order_by(Author.id)).scalars()],'commodities':[x.to_dict() for x in s.execute(select(Commodity).order_by(Commodity.id)).scalars()],'members':[dict(r._mapping) for r in s.execute(select(User.id,User.name,User.role,User.enabled).where(func.coalesce(User.status,1)==1).order_by(User.id))]}


def commodity_usage(s,cid):
    """统计有多少份报告在当前章节配置里引用了这个品种。

    章节的 ``commodity_ids`` 存在报告快照的 JSON 里，没有外键，只能逐份解析；
    报告量在千级以内，扫一遍比维护一张关联表更省事，也不会出现两份真相。
    """
    count=0
    for (raw,) in s.execute(select(Report.config_snapshot)):
        try:
            config=json.loads(raw or '{}')
        except Exception:
            continue
        if any(int(cid) in [int(x) for x in (section or {}).get('commodity_ids') or []
                            if str(x).lstrip('-').isdigit()]
               for section in config.get('sections') or []):
            count+=1
    return count


def _released_author_name(s,name,aid):
    """软删除后腾出唯一姓名，避免以后加同名作者撞唯一约束。

    行要留着（署名快照、审计都对得上），只能改名：后缀「（已删除）」，撞名再拼 id。
    """
    base=name if name.endswith('（已删除）') else name+'（已删除）'
    candidate=base[:191]
    if s.execute(select(Author.id).where(Author.name==candidate)).first() is None:
        return candidate
    return (base[:180]+'#'+str(aid))[:191]


def delete_author(s,aid):
    """删除作者（逻辑删除）：状态置 0、行保留。

    历史研报的署名是创建时拍下的快照（姓名与资格证号都在 metadata 里），
    所以删掉作者不会让旧报告署名指向空处，也不需要拦住「已署名」的作者。
    """
    row=s.get(Author,aid)
    if not row:raise ValueError('作者不存在')
    original=row.name
    row.status=0;row.enabled=0
    row.name=_released_author_name(s,original,aid)
    s.flush()
    return {'ok':True,'id':aid,'name':original}


def delete_commodity(s,cid):
    """删除品种。子品种与已被报告引用的品种都不允许删，避免留下指向空处的章节配置。"""
    row=s.get(Commodity,cid)
    if not row:
        raise ValueError('品种不存在')
    children=s.execute(select(Commodity.name).where(Commodity.parent_id==cid)).scalars().all()
    if children:
        raise ValueError('「%s」下还有 %d 个品种（%s），请先删除或移出子品种'
                         % (row.name,len(children),'、'.join(children[:3])))
    used=commodity_usage(s,cid)
    if used:
        raise ValueError('「%s」已被 %d 份报告的章节引用，不能删除；如不再使用请改为停用'
                         % (row.name,used))
    name=row.name
    s.delete(row)
    # 指标上的品种是文本冗余列，品种删掉后它就成了指向空处的名字，一并清空
    s.execute(update(db.DimIndicator).where(db.DimIndicator.commodity==name).values(commodity=''))
    s.flush()
    return {'ok':True,'id':cid,'name':name}

def meta(r):return json.loads(r['metadata']) if r['metadata'] else None
def editable(r):return r['status'] in ['草稿','已退回']
def participant(r,u):
    m=meta(r)
    return r['author']==u['id'] or bool(m and u['id'] in m['collaborators'])

def can_view(s,r,u):
    if 'deleted' in r.keys() and r['deleted']:return False
    if u['role']=='admin' or participant(r,u):return True
    m=meta(r)
    if r['status']=='已发布' and (not m or m['public']):return True
    if r['status']=='已撤销':return False
    if not m:
        return bool(r['document'] and e.eligibility(s,r,u)) or (not r['document'] and r['status'] in ['研究复核','合规审核','待发布'] and u['role'] in ['reviewer','compliance','publisher'])
    cfg=json.loads(r['config_snapshot'])
    if any(u['id'] in n['users'] for n in cfg['workflow']):return True
    if s.execute(select(Event.id).where(Event.report_id==r['id'],Event.actor==u['name'],Event.action.in_(['通过','退回','发布'])).limit(1)).first():return True
    return bool(e.eligibility(s,r,u)) if r['status'] not in ['草稿','已退回','已发布'] else False

def section_allowed(r,u,section):
    return editable(r) and section.get('state','未提交')!='已提交' and (u['id'] in section.get('editors',[]) if meta(r)['collaboration']=='shared' else r['author']==u['id'])

def chapter_clean(s,r,doc,section,blocks,refresh=False):
    cfg=json.loads(r['config_snapshot']);cfg['sections']=[{'id':section['id'],'title':section['title'],'required':section['required'],'group':section.get('group',''),'label':section.get('label','')}]
    test={'layout':doc['layout'],'sections':[{'id':section['id'],'blocks':blocks}]}
    return e.validate_document(s,test,cfg,{'sections':[section]},refresh)['sections'][0]['blocks']

def align_section_config(config, doc):
    """Keep current-report chapter definitions aligned with its editable document."""
    previous={item['id']:item for item in config.get('sections',[])}
    fields={'title':'','group':'','label':'','type':'','required':False,'commodity_ids':[]}
    config['sections']=[{**previous.get(section['id'],{}),'id':section['id'],
        **{key:section.get(key,previous.get(section['id'],{}).get(key,default)) for key,default in fields.items()},
        'default':previous.get(section['id'],{}).get('default','')} for section in doc['sections']]


def renumber_chapters(doc):
    """Reorder ordinary numeric chapter labels within each group; custom labels stay intact."""
    groups={}
    for section in doc['sections']:groups.setdefault(section.get('group',''),[]).append(section)
    for sections in groups.values():
        labels=[str(section.get('label') or '').strip() for section in sections]
        numeric=[label for label in labels if re.fullmatch(r'[0-9]{1,3}',label)]
        if not numeric or any(label and not re.fullmatch(r'[0-9]{1,3}',label) for label in labels):continue
        width=max(len(label) for label in numeric)
        for index,section in enumerate(sections,1):
            label=str(index).zfill(width)
            if section.get('label')!=label:
                section['label']=label;section['revision']=section.get('revision',0)+1
                if section.get('state')=='已提交':section['state']='未提交'


def save_doc(s,r,u,doc,stamp,snapshot,event,action,note='',metadata=None,title=None):
    md=metadata or meta(r);cfg=json.loads(r['config_snapshot'])
    r.document=e.dump(doc);r.body=e.plain(doc,cfg);r.metadata_=e.dump(md)
    r.title=title if title is not None else r['title'];r.version=(r['version'] or 1)+1;r.updated=stamp()
    snapshot(s,r,u);event(s,r,u,action,note)
    return {'ok':True,'version':r.version},200

def handle(s,path,d,u,stamp,snapshot,event,checks):
    if path=='/api/reports' and d.get('inherit_id'):
        source=s.get(Report,int(d['inherit_id']))
        if not source or not can_view(s,source,u):return {'error':'无权继承此报告'},403
    if path in ['/api/catalog','/api/category-tree']:
        if u['role']!='admin':return {'error':'仅管理员可管理基础资料'},403
        if path=='/api/category-tree' and str(d.get('action') or '')=='delete':
            """删除分类：先挡住会丢数据的三种情况（子分类、已有研报、被审批流引用），再删。

            分类本身没有外键约束，所以顺手清掉 migration 映射；配置事件保留下来
            当作审计痕迹（category_id 悬空不影响任何读取路径）。
            """
            try:rid=int(d.get('id') or 0)
            except (TypeError,ValueError):raise ValueError('缺少要删除的分类')
            row=s.get(Category,rid)
            if not row:raise ValueError('分类不存在')
            children=s.execute(select(Category.id).where(Category.parent_id==rid)).scalars().all()
            if children:raise ValueError('该分类下还有 %d 个子分类，请先删除子分类'%len(children))
            used=s.execute(select(Report.id).where(Report.category_id==rid,Report.deleted==0)).scalars().all()
            if used:raise ValueError('该分类下已有 %d 篇研报，不能删除；不再使用时请改为停用'%len(used))
            flow_names=[]
            for flow in s.execute(select(ApprovalFlow)).scalars():
                try:ids=json.loads(flow.category_ids or '[]')
                except (TypeError,ValueError):ids=[]
                if rid in ids:flow_names.append(flow.name or '未命名流程')
            if flow_names:raise ValueError('该分类已被审批流「%s」引用，请先在审批流设置里移除'%flow_names[0])
            label,name,parent,revision=row.label,row.name,row.parent_id,row.revision
            s.execute(delete(CategoryMigration).where(CategoryMigration.category_id==rid))
            s.add(ConfigEvent(category_id=rid,actor=u['name'],config=e.dump({'tree_delete':{'label':label,'name':name,'parent_id':parent}}),revision=revision,at=stamp()))
            s.delete(row)
            return {'ok':True},200
        if path=='/api/catalog':
            if str(d.get('action') or '')=='delete':
                kind=str(d.get('kind') or '')
                if kind not in ['commodities','authors']:raise ValueError('该资料类型不支持删除')
                label='品种' if kind=='commodities' else '作者'
                try:rid=int(d.get('id') or 0)
                except (TypeError,ValueError):raise ValueError('缺少要删除的%s'%label)
                if not rid:raise ValueError('缺少要删除的%s'%label)
                return (delete_commodity(s,rid) if kind=='commodities' else delete_author(s,rid)),200
            kind=d['kind'];name=e.text(d['name'],80).strip();enabled=int(bool(d.get('enabled',True)));rid=int(d['id']) if d.get('id') else None
            if not name or kind not in ['authors','commodities']:raise ValueError('资料类型或名称无效')
            if kind=='authors':
                types=d.get('types',['日报','周报','专题','调研纪要'])
                if not isinstance(types,list) or not types:raise ValueError('请选择适用报告类型')
                types=[e.text(x,30) for x in types]
                lic=e.text(d.get('license',''),40).strip()
                if rid:
                    row=s.get(Author,rid)
                    if not row:raise ValueError('作者不存在')
                    row.name=name;row.types=e.dump(types);row.enabled=enabled;row.license=lic
                else:
                    row=Author(name=name,types=e.dump(types),enabled=enabled,license=lic)
                    s.add(row);s.flush();rid=row.id
            else:
                parent=int(d['parent_id']) if d.get('parent_id') else None
                if parent:
                    p=s.get(Commodity,parent)
                    if not p or p.parent_id or parent==rid:raise ValueError('品种仅支持两级分类')
                    if rid and s.execute(select(Commodity.id).where(Commodity.parent_id==rid).limit(1)).first():raise ValueError('有子品种的分类不能移为二级')
                code=e.text(d.get('code',''),40).strip().upper()
                if parent:
                    # 品种以合约为唯一标识：必须填、全局唯一；板块不占编码
                    if not code:raise ValueError('请填写合约代码：品种以合约代码作为唯一标识')
                    if not re.fullmatch(r'[A-Z0-9/,\-]{1,40}',code):raise ValueError('合约代码只能用字母、数字与斜杠')
                    taken=s.execute(select(Commodity.name).where(Commodity.code==code,
                                                                 Commodity.id!=(rid or 0))).scalars().first()
                    if taken:raise ValueError('合约代码 %s 已被「%s」占用，请换一个'%(code,taken))
                else:
                    code=''
                exchange=e.text(d.get('exchange',''),10).strip().upper()
                if exchange and exchange not in EXCHANGES:raise ValueError('交易所只能填 SHFE / INE / DCE / CZCE / GFEX / CFFEX')
                aliases=d.get('aliases') or []
                if isinstance(aliases,str):
                    text_aliases=aliases.strip()
                    if text_aliases.startswith('['):
                        try:aliases=json.loads(text_aliases)
                        except ValueError:raise ValueError('别名格式不正确')
                    else:aliases=re.split(r'[,，\s]+',text_aliases)
                if not isinstance(aliases,list):raise ValueError('别名格式不正确')
                aliases=list(dict.fromkeys(e.text(x,20).strip() for x in aliases if e.text(x,20).strip()))[:12]
                aliases_text=e.dump(aliases) if aliases else ''
                if rid:
                    row=s.get(Commodity,rid)
                    if not row:raise ValueError('品种不存在')
                    row.name=name;row.parent_id=parent;row.code=code;row.enabled=enabled
                    row.exchange=exchange if parent else ''
                    row.aliases=aliases_text if parent else ''
                else:
                    row=Commodity(name=name,parent_id=parent,code=code,enabled=enabled,
                                  exchange=exchange if parent else '',
                                  aliases=aliases_text if parent else '')
                    s.add(row);s.flush();rid=row.id
            return {'id':rid},200
        label=e.text(d['label'],80).strip();parent=int(d['parent_id']) if d.get('parent_id') else None;rid=int(d['id']) if d.get('id') else None;nodes={n['id']:n for n in tree(s)}
        if not label or '/' in label:raise ValueError('名称必填；层级通过上级分类设置')
        if rid and rid not in nodes:raise ValueError('分类不存在')
        if parent and parent not in nodes:raise ValueError('上级分类不存在')
        descendants=set();pending=[rid] if rid else []
        while pending:
            p=pending.pop();descendants.add(p);pending.extend(n['id'] for n in nodes.values() if n['parent_id']==p)
        if parent in descendants:raise ValueError('不能移动到自身或子分类下')
        level=nodes[parent]['depth']+1 if parent else 1;height=max((nodes[x]['depth']-nodes[rid]['depth'] for x in descendants),default=0)
        if level+height>3:raise ValueError('研报分类最多三级')
        if parent and not nodes[parent]['folder']:
            if s.execute(select(Report.id).where(Report.category_id==parent).limit(1)).first():raise ValueError('已有报告的末级分类不能直接变成父分类')
            s.get(Category,parent).folder=1
        if rid:
            row=s.get(Category,rid)
            row.label=label;row.parent_id=parent;row.sort_order=int(d.get('sort_order',0));row.enabled=int(bool(d.get('enabled',True)))
        else:
            cfg=s.execute(select(Category.config).order_by(Category.folder,Category.id).limit(1)).scalar()
            row=Category(name='__new__'+e.uid(),label=label,parent_id=parent,sort_order=int(d.get('sort_order',0)),
                         enabled=int(bool(d.get('enabled',True))),folder=int(bool(d.get('folder',False))),config=cfg)
            s.add(row);s.flush();rid=row.id
        # Build all paths before updating to avoid collisions on parent renames.
        nodes={x.id:x for x in s.execute(select(Category)).scalars().all()}
        def full(n):return full(nodes[n.parent_id])+' / '+n.label if n.parent_id else n.label
        paths={i:full(n) for i,n in nodes.items()}
        if len(set(paths.values()))!=len(paths):raise ValueError('同一上级下已有同名分类')
        for n in nodes.values():n.name='__move__'+str(n.id)
        s.flush()
        for i,name in paths.items():nodes[i].name=name
        s.flush()
        s.add(ConfigEvent(category_id=rid,actor=u['name'],config=e.dump({'tree_change':d}),revision=nodes[rid].revision,at=stamp()))
        return {'id':rid},200
    if path=='/api/categories':
        if u['role']!='admin':return {'error':'仅管理员可配置分类'},403
        if d.get('id'):
            cat=s.get(Category,int(d['id']))
            if cat and cat.folder:return {'error':'请在末级分类配置研报结构'},400
            if cat and d['name']!=cat.name:return {'error':'分类名称及层级请在分类树中调整'},400
        else:
            parts=[x.strip() for x in d['name'].split('/') if x.strip()]
            if not 1<=len(parts)<=3:raise ValueError('分类最多三级')
            result=e.handle(s,path,d,u,stamp,snapshot,event,checks)
            if result[1]!=200:return result
            rid=result[0]['id'];parent=None;prefix=[]
            for label in parts[:-1]:
                prefix.append(label);name=' / '.join(prefix)
                row=s.execute(select(Category).where(Category.name==name)).scalars().first()
                if row:
                    if not row.folder:raise ValueError('上级是现有末级分类，请通过分类树调整')
                    parent=row.id
                else:
                    row=Category(name=name,label=label,parent_id=parent,folder=1,config=e.dump(d['config']))
                    s.add(row);s.flush();parent=row.id
            target=s.get(Category,rid);target.label=parts[-1];target.parent_id=parent
            return result
        return None
    if path=='/api/reports' and d.get('manual'):
        if u['role'] not in ['admin','researcher']:return {'error':'无创建权限'},403
        nodes={x['id']:x for x in tree(s)};node=nodes.get(int(d.get('category_id') or 0))
        if not node or node['folder'] or not node['effective_enabled']:return {'error':'请选择已启用的末级分类'},400
        by=s.get(Author,int(d.get('byline_id') or 0))
        if by and (not by.enabled or by.status==0):by=None
        cat=s.get(Category,node['id']);cfg=json.loads(cat.config)
        if not by or cfg['kind'] not in json.loads(by.types):raise ValueError('署名作者未启用或不适用于该报告类型')
        commodity=s.execute(select(Commodity).where(Commodity.name==d.get('commodity',''),Commodity.enabled==1)).scalars().first()
        if not commodity:raise ValueError('研究品种未启用')
        if commodity.parent_id:
            parent=s.get(Commodity,commodity.parent_id)
            if not parent or not parent.enabled:raise ValueError('品种父级已停用')
        collaboration=d.get('collaboration','personal');collaborators=list(dict.fromkeys(int(x) for x in d.get('collaborators',[])))
        if collaboration not in ['personal','shared']:raise ValueError('协作方式无效')
        collaborators=[x for x in collaborators if x!=u['id']]
        if collaboration=='shared' and not collaborators:raise ValueError('多人报告需要至少一名协作人')
        if collaboration=='personal':collaborators=[]
        for person in collaborators:
            row=s.get(User,person)
            if not row or not row.enabled or row.status==0 or row.role not in ['researcher','admin']:raise ValueError('协作人必须为已启用的研究员或管理员')
        date=e.text(d.get('report_date',''),10);datetime.date.fromisoformat(date)
        layout=d.get('layout',cfg['layout'])
        if layout not in ['flow','grid','free']:raise ValueError('布局无效')
        inherited=d.get('inherit_id')
        if inherited:
            source=s.get(Report,int(inherited))
            if not source or not can_view(s,source,u):return {'error':'无权继承此报告'},403
        result=e.handle(s,path,d,u,stamp,snapshot,event,checks)
        if result[1]!=200:return result
        rid=result[0]['id'];r=s.get(Report,rid);cfg=json.loads(r.config_snapshot);doc=json.loads(r.document);cfg['layout']=layout;doc['layout']=layout
        assignment_map={}
        if 'section_assignments' in d:
            items=d['section_assignments']
            if collaboration!='shared' or not isinstance(items,list) or len(items)!=len(doc['sections']):raise ValueError('章节分工与当前报告结构不一致，请重新选择分类或继承报告')
            valid_ids={x['id'] for x in doc['sections']};allowed={u['id'],*collaborators}
            for item in items:
                if not isinstance(item,dict):raise ValueError('章节分工格式无效')
                sid=item.get('section_id');people=item.get('editors')
                if sid not in valid_ids or sid in assignment_map:raise ValueError('章节不存在或重复')
                if not isinstance(people,list) or not people:raise ValueError('每章至少需要一位编辑人')
                editors=list(dict.fromkeys(int(x) for x in people))
                if not set(editors)<=allowed:raise ValueError('章节编辑人必须为创建人或本次选择的协作人')
                assignment_map[sid]=editors
        for section in doc['sections']:
            template=next((x for x in cfg['sections'] if x['id']==section['id']),{})
            # 日度策略各章节按合集对应到板块品种；其他分类未配置时退回本报告的品种
            linked=template.get('commodity_ids')
            if linked is None or (not linked and '日度策略' not in (cat.name or '')):linked=[commodity.id]
            section.update(editors=assignment_map.get(section['id'],[u['id']]),tags=[],type=template.get('type',''),group=template.get('group',''),label=template.get('label',''),commodity_ids=linked,state='未提交',revision=1)
        if layout=='free':
            index=0
            for section in doc['sections']:
                for block in section['blocks']:
                    for key,val in {'x':30,'y':70+index*230,'width':620,'height':210}.items():block.setdefault(key,val)
                    index+=1
        md={'schema':1,'summary':e.text(d.get('summary',''),2000),'byline_id':by.id,'byline':by.name,'byline_license':by.license or '','report_date':date,'collaboration':collaboration,'collaborators':collaborators,'public':bool(d.get('public',True)),'layout':layout,'creation':'inherit' if inherited else 'new','template_section_ids':[section['id'] for section in cfg['sections']]}
        r.document=e.dump(doc);r.config_snapshot=e.dump(cfg);r.metadata_=e.dump(md)
        first=s.execute(select(Version).where(Version.report_id==rid,Version.version==1)).scalars().first()
        if first:
            first.document=e.dump(doc);first.config_snapshot=e.dump(cfg);first.metadata_=e.dump(md)
        return result
    if not d.get('id') or path not in ['/api/save','/api/refresh','/api/transition','/api/generate','/api/check','/api/convert','/api/chapter/save','/api/chapter/submit','/api/chapter/reopen','/api/chapters','/api/report-info','/api/personal-save']:return None
    r=s.get(Report,int(d['id']))
    if not r:return {'error':'报告不存在'},404
    if not can_view(s,r,u):return {'error':'无权访问此报告'},403
    m=meta(r)
    if not m:return None
    if path in ['/api/save','/api/refresh']:return {'error':'新版协作报告请按章节保存，不能覆盖整篇文档'},400
    if path=='/api/check':return None
    if path=='/api/transition':
        if d['action']=='提交' and m['collaboration']=='shared':
            from report_writer import pending_sections
            if pending_sections(s,r['id']):return {'error':'还有生成中或待确认的 AI 候选，请章节负责人处理后再发起审批'},400
        if d['action']=='提交' and m['collaboration']=='shared' and any(x.get('state')!='已提交' for x in json.loads(r.document)['sections']):return {'error':'多人报告须全部章节提交后才能发起审批'},400
        return None
    doc=json.loads(r.document);section=next((x for x in doc['sections'] if x['id']==d.get('section_id')),None)
    if path=='/api/generate':
        if not section or not section_allowed(r,u,section):return {'error':'当前账号不能生成此章节内容'},403
        return None
    s.flush();doc=json.loads(r.document);m=meta(r);section=next((x for x in doc['sections'] if x['id']==d.get('section_id')),None)
    if not editable(r):return {'error':'报告已送审或发布，不能修改'},403
    if path=='/api/personal-save':
        if m['collaboration']!='personal' or r['author']!=u['id']:return {'error':'仅个人报告创建人可保存整篇'},403
        if int(d['version'])!=r['version']:return {'error':'报告已更新，请刷新后合并'},409
        supplied={x['id']:x for x in d['document']['sections']}
        if set(supplied)!={x['id'] for x in doc['sections']}:raise ValueError('章节结构不一致')
        for sec in doc['sections']:
            sec['blocks']=chapter_clean(s,r,doc,sec,supplied[sec['id']]['blocks'],bool(d.get('refresh')));sec['revision']+=1
        ids=[b['id'] for x in doc['sections'] for b in x['blocks']]
        if len(ids)!=len(set(ids)):raise ValueError('组件标识重复')
        return save_doc(s,r,u,doc,stamp,snapshot,event,'保存个人研报')
    if path=='/api/report-info':
        if r['author']!=u['id']:return {'error':'仅创建人可修改基础信息'},403
        if int(d['version'])!=r['version']:return {'error':'报告版本已更新，请刷新'},409
        title=e.text(d['title'],200).strip()
        if not title:raise ValueError('标题必填')
        m['summary']=e.text(d.get('summary',m['summary']),2000);m['public']=bool(d.get('public',m['public']))
        if 'byline_id' in d and int(d['byline_id'])!=m['byline_id']:
            by=s.get(Author,int(d['byline_id']))
            if by and (not by.enabled or by.status==0):by=None
            if not by or r['kind'] not in json.loads(by.types):raise ValueError('署名作者不可用或不适用于本报告类型')
            m.update(byline_id=by.id,byline=by.name,byline_license=by.license or '')
        if 'report_date' in d:
            date=e.text(d['report_date'],10);datetime.date.fromisoformat(date);m['report_date']=date
        return save_doc(s,r,u,doc,stamp,snapshot,event,'更新报告基础信息',metadata=m,title=title)
    if path=='/api/chapters':
        if r['author']!=u['id']:return {'error':'仅创建人可管理章节'},403
        if int(d['version'])!=r['version']:return {'error':'结构版本已更新，请刷新'},409
        action=d['action']
        if action=='assign':
            if m['collaboration']!='shared':raise ValueError('仅多人研报支持集中章节分工')
            assignments=d.get('assignments')
            if not isinstance(assignments,list) or not assignments or len(assignments)>30:raise ValueError('请选择要调整的章节')
            current={x['id']:x for x in doc['sections']};seen=set();changes=[]
            for item in assignments:
                if not isinstance(item,dict):raise ValueError('章节分工格式无效')
                sid=item.get('section_id');raw=item.get('editors')
                if sid in seen or sid not in current:raise ValueError('章节不存在或重复')
                seen.add(sid)
                if not isinstance(raw,list) or not raw:raise ValueError('每章至少需要一位编辑人')
                editors=list(dict.fromkeys(int(x) for x in raw))
                if not set(editors)<=set([r['author']]+m['collaborators']):raise ValueError('编辑人必须为创建人或协作人')
                for uid in editors:
                    person=s.get(User,uid)
                    if not person or not person.enabled or person.status==0 or person.role not in ['admin','researcher']:raise ValueError('编辑人必须为启用的管理员或研究员')
                target=current[sid]
                if set(editors)==set(target.get('editors',[])):continue
                if target.get('state')=='已提交':return {'error':'已提交章节须先撤销提交后再调整分工'},400
                changes.append((target,editors))
            if not changes:return {'ok':True,'version':r['version'],'changed':False},200
            for target,editors in changes:
                target['editors']=editors;target['revision']=target.get('revision',0)+1
            return save_doc(s,r,u,doc,stamp,snapshot,event,'批量调整章节分工',
                            '；'.join((target.get('title') or target['id'])+'：'+','.join(str(x) for x in editors) for target,editors in changes))
        if action=='add':
            if len(doc['sections'])>=30:raise ValueError('最多30章')
            doc['sections'].append({'id':e.uid(),'title':'新增章节','required':False,'blocks':[],'editors':[u['id']],'tags':[],'commodity_ids':[],'state':'编辑中','revision':1})
        else:
            if not section:raise ValueError('章节不存在')
            if section['state']=='已提交':return {'error':'请先撤销章节提交'},400
            i=doc['sections'].index(section)
            if action=='remove':
                if len(doc['sections'])==1:raise ValueError('至少保留一章')
                doc['sections'].pop(i)
            elif action in ['up','down']:
                j=i+(-1 if action=='up' else 1)
                if 0<=j<len(doc['sections']):doc['sections'][i],doc['sections'][j]=doc['sections'][j],doc['sections'][i]
            elif action=='edit':
                title=e.text(d.get('title') or '',100).strip();editors=list(dict.fromkeys(int(x) for x in d.get('editors',[])))
                # 章节名称允许留空（版面只显示编号），仅校验编辑人
                if not editors or not set(editors)<=set([r['author']]+m['collaborators']):raise ValueError('编辑人必须为创建人或协作人')
                tags=d.get('tags',[]);commodity_ids=list(dict.fromkeys(int(x) for x in d.get('commodity_ids',[])))
                if not isinstance(tags,list) or len(tags)>20:raise ValueError('标签格式无效')
                for cid in commodity_ids:
                    item=s.get(Commodity,cid)
                    if not item or not item.enabled:raise ValueError('关联品种不存在或已停用')
                section.update(title=title,editors=editors,tags=[e.text(x,30) for x in tags],commodity_ids=commodity_ids,revision=section['revision']+1)
                for key,limit in [('group',60),('label',20),('type',80)]:
                    if key in d:section[key]=e.text(d[key],limit).strip()
                if 'required' in d:
                    if type(d['required']) is not bool:raise ValueError('必填设置无效')
                    section['required']=d['required']
            else:raise ValueError('不支持的章节操作')
        cfg=json.loads(r.config_snapshot)
        if action in ['add','remove','up','down']:renumber_chapters(doc)
        align_section_config(cfg,doc)
        if action=='edit' and 'default' in d:
            next(item for item in cfg['sections'] if item['id']==section['id'])['default']=e.text(d['default'],50000)
        r.config_snapshot=e.dump(cfg)
        return save_doc(s,r,u,doc,stamp,snapshot,event,'管理报告章节',action)
    if not section:raise ValueError('章节不存在')
    if int(d['revision'])!=section['revision']:return {'error':'此章节已有新版本，请刷新后合并修改'},409
    # 章节名称允许为空，审计备注退回编号，避免事件里只有空白
    sname=section['title'] or section.get('label','')
    if path=='/api/chapter/reopen':
        if section['state']!='已提交' or (u['id'] not in section['editors'] and r['author']!=u['id']):return {'error':'无权撤销此章节提交'},403
        section['state']='未提交';section['revision']+=1
        return save_doc(s,r,u,doc,stamp,snapshot,event,'撤销章节提交',sname)
    if not section_allowed(r,u,section):return {'error':'无权编辑此章节，或章节已提交锁定'},403
    if path=='/api/chapter/save':
        blocks=chapter_clean(s,r,doc,section,d['blocks'],bool(d.get('refresh',False)))
        other_ids={b['id'] for x in doc['sections'] if x['id']!=section['id'] for b in x['blocks']}
        if any(b['id'] in other_ids for b in blocks):raise ValueError('组件标识与其他章节重复')
        section['blocks']=blocks;section['revision']+=1
        if section['state']=='编辑中':section['state']='未提交'
        return save_doc(s,r,u,doc,stamp,snapshot,event,'刷新章节数据' if d.get('refresh') else '保存章节',sname)
    if path=='/api/chapter/submit':
        if m['collaboration']=='shared':
            from report_writer import pending_sections
            if section['id'] in pending_sections(s,r['id']):return {'error':'本章还有待确认的 AI 候选，请负责人采用或放弃后再提交'},400
        if not any(b.get('text','').strip() or b.get('data') for b in section['blocks']):return {'error':'空章节不能提交'},400
        section['state']='已提交';section['revision']+=1
        return save_doc(s,r,u,doc,stamp,snapshot,event,'提交章节',sname)
    return {'error':'不支持的操作'},400
