# 数据来源

训练题、原始 `data.json`、环境、四份原 Skill 和评分器来自固定提交的 [SkillsBench 原题](https://github.com/benchflow-ai/skillsbench/tree/b63b7b2850226b6aa4fb5929a8c1ac7bc4d9a6af/tasks/bike-rebalance)。纽约泛化题沿用原题的坐标，需求取自 [Citi Bike 2014 行程归档](https://s3.amazonaws.com/tripdata/2014-citibike-tripdata.zip) 中 1–3 月的公开行程。

芝加哥从 [Divvy 同期行程和站点归档](https://divvy-tripdata.s3.amazonaws.com/Divvy_Stations_Trips_2014_Q1Q2.zip) 取出运营方公布的站点表。在市中心 Loop 设一个车库，选择 2014 年 1 月 1 日已营业、至少有 20 个车桩且离车库最近的 15 个站。[入选站点与归档成员](divvy_stations.json) · [Divvy 数据说明](https://divvybikes.com/system-data)

两地均统计 2014 年 1–3 月当地时间 08:00–10:00、13:00–15:00 的起终点事件，计入窗口起点时刻，排除终点时刻。以骑入减骑出得到各站净调拨目标。[纽约计数](trip_counts.csv)和[芝加哥计数](divvy_trip_counts.csv)均为站点级汇总。泛化题统一设每站可用 20 个车桩、起始 10 辆车，这两项是实验设定。

逐站净调拨量和最低总成本通过精确优化获得。构造器枚举可访问的站点集合，计算放宽车载量后的成本下界，再寻找达到该下界且满足车载量的路线。入选日期的四个实例均有可行的最优路线，逐站最优净调拨量唯一。[构造代码](../tools/build_groups.py) · [冻结日期和分组](../evaluation/manifest.json)
