"""ORM 模型：全局规则版本、字典、单据。"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, JSON, Float
from sqlalchemy.sql import func
from .database import Base


class RuleVersion(Base):
    """全局规则版本：一个版本 = 146 条规则 + 全部系数快照。"""
    __tablename__ = "rule_version"
    id = Column(Integer, primary_key=True, autoincrement=True)
    version_no = Column(Integer, unique=True, nullable=False, index=True)
    note = Column(String(300), default="")
    rules_json = Column(Text, nullable=False)      # [{"cell","expr","deps","label"}]
    coeff_json = Column(Text, nullable=False)      # {"BC43":0.8,...}
    is_current = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, server_default=func.now())


class DictItem(Base):
    """数据字典词条，单表多类型。"""
    __tablename__ = "dict_item"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dict_type = Column(String(40), nullable=False, index=True)
    value = Column(String(200), nullable=False)
    label = Column(String(200), default="")
    extra = Column(JSON, default=dict)             # 预留 default_thickness / default_density_key
    sort_order = Column(Integer, default=0)
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    __table_args__ = (
        # 同类型同值唯一（普通索引即可，逻辑层判重）
    )


class Order(Base):
    """加工单据。输入值 + 计算结果都固化，含当时的规则版本与系数快照。"""
    __tablename__ = "work_order"
    id = Column(Integer, primary_key=True, autoincrement=True)
    order_no = Column(String(80), index=True)       # 单据编号（可自动生成）
    customer = Column(String(200), index=True)      # 客户代码（冗余便于查询）
    project = Column(String(200), index=True)       # 项目名称
    contract_no = Column(String(120), index=True)   # 合同编号
    product_model = Column(String(120))
    transformer_model = Column(String(120))

    input_data = Column(Text, nullable=False)       # JSON: {"AI3":"...","BF3":"高密度",...}
    output_data = Column(Text, nullable=False)      # JSON: {"N2":"...","AE12":14.37,...}

    rule_version_id = Column(Integer, nullable=False)
    coeff_snapshot = Column(Text, nullable=False)   # 系数快照 JSON
    source = Column(String(20), default="manual")   # manual / import
    source_file = Column(String(300), default="")
    note = Column(Text, default="")
    deleted = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, server_default=func.now(), index=True)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class Meta(Base):
    """通用键值元数据（如当前版本号指针）。"""
    __tablename__ = "meta"
    key = Column(String(60), primary_key=True)
    value = Column(Text)
