return {
	{
		id = 4133006,
		name = "买一赠一",
		quality = 5,
		qualityName = "臻藏",
		group = 0,
		levelMax = 5,
		score = 500,
		special = true,
		show = true,
		src = "任意卡包都有概率获得",
		desc = "【仅艾卡】主动技能造成持续伤害；战术技能对怪物伤害提升，若命中单个怪物刷新CD。",
		descShort = "【仅艾卡】主动技能造成持续伤害，战术技能对怪物伤害提升，若命中单个怪物刷新CD",
		attrs = {
			{
				id = 910,
				name = "【通用无符号整数】",
				active = false,
				fmtOnly = true,
			},
			{
				id = 910,
				name = "【通用无符号整数】",
				active = false,
				fmtOnly = true,
			},
			{
				id = 910,
				name = "【通用无符号整数】",
				active = false,
				fmtOnly = true,
			},
			{
				id = 910,
				name = "【通用无符号整数】",
				active = false,
				fmtOnly = true,
			},
			{
				id = 910,
				name = "【通用无符号整数】",
				active = false,
				fmtOnly = true,
			},
			{
				id = 900,
				name = "【通用无符号整数百分比】",
				active = false,
				fmtOnly = true,
			},
			{
				id = 900,
				name = "【通用无符号整数百分比】",
				active = false,
				fmtOnly = true,
			},
		},
		levels = {
			{
				lv = 0,
				params = { 0, 0, 0, 0, 0, 0, 0 },
				text = "【仅艾卡】主动技能造成持续伤害；战术技能对怪物伤害提升，若命中单个怪物刷新CD。",
			},
			{
				lv = 1,
				params = { 100, 1, 1, 1, 2, 0.1, 0.1 },
				text = "【仅艾卡】主动技能造成持续伤害；战术技能对怪物伤害提升，若命中单个怪物刷新CD。",
			},
			{
				lv = 2,
				params = { 80, 1, 2, 2, 4, 0.2, 0.2 },
				text = "【仅艾卡】主动技能造成持续伤害；战术技能对怪物伤害提升，若命中单个怪物刷新CD。",
			},
			{
				lv = 3,
				params = { 60, 1, 3, 3, 6, 0.2, 0.2 },
				text = "【仅艾卡】主动技能造成持续伤害；战术技能对怪物伤害提升，若命中单个怪物刷新CD。",
			},
			{
				lv = 4,
				params = { 30, 1, 4, 4, 8, 0.2, 0.2 },
				text = "【仅艾卡】主动技能造成持续伤害；战术技能对怪物伤害提升，若命中单个怪物刷新CD。",
			},
			{
				lv = 5,
				params = { 20, 1, 5, 5, 10, 0.3, 0.3 },
				text = "【仅艾卡】主动技能造成持续伤害；战术技能对怪物伤害提升，若命中单个怪物刷新CD。",
			},
		},
		descSuper = "【仅艾卡】<br>每{0}秒积攒一层【买一赠一】，最多积攒{2}层，当战术技能仅命中一只怪物时，将会自动消耗{1}层并刷新战术技能。<br>战术技能对怪物伤害提升{5}。<br>主动技能会对范围内怪物造成持续伤害，满怒每秒伤害{4}，非满怒每秒伤害{3}。<br>",
		tagIds = { 8 },
		tags = { "角色专属" },
		upgrade = {
			{
				idx = 1,
				mat = {
					{
						tagId = 7,
						tag = "贵重",
						quality = 4,
						qualityName = "完美",
						num = 2,
						name = "贵重·完美",
					},
				},
				powder = {
					id = 16,
					name = "激化晶体",
					num = 120,
				},
				money = {
					id = 14,
					name = "联合币",
					num = 80000,
				},
			},
			{
				idx = 2,
				mat = {
					{
						tagId = 7,
						tag = "贵重",
						quality = 4,
						qualityName = "完美",
						num = 3,
						name = "贵重·完美",
					},
				},
				powder = {
					id = 16,
					name = "激化晶体",
					num = 240,
				},
				money = {
					id = 14,
					name = "联合币",
					num = 120000,
				},
			},
			{
				idx = 3,
				mat = {
					{
						tagId = 7,
						tag = "贵重",
						quality = 5,
						qualityName = "臻藏",
						num = 1,
						name = "贵重·臻藏",
					},
				},
				powder = {
					id = 16,
					name = "激化晶体",
					num = 480,
				},
				money = {
					id = 14,
					name = "联合币",
					num = 160000,
				},
			},
			{
				idx = 4,
				mat = {
					{
						tagId = 7,
						tag = "贵重",
						quality = 5,
						qualityName = "臻藏",
						num = 2,
						name = "贵重·臻藏",
					},
				},
				powder = {
					id = 16,
					name = "激化晶体",
					num = 960,
				},
				money = {
					id = 14,
					name = "联合币",
					num = 200000,
				},
			},
		},
		powderDust = {
			{
				id = 16,
				name = "激化晶体",
				num = 120,
			},
			{
				id = 16,
				name = "激化晶体",
				num = 240,
			},
			{
				id = 16,
				name = "激化晶体",
				num = 360,
			},
			{
				id = 16,
				name = "激化晶体",
				num = 480,
			},
			{
				id = 16,
				name = "激化晶体",
				num = 640,
			},
		},
		packs = {
			{
				id = 4103301,
				name = "芯元气运礼盒",
				weight = 2,
				total = 1000,
				fixed = false,
				rate = 0.002,
			},
		},
	},
	{
		id = 4134109,
		name = "替身玩偶",
		quality = 4,
		qualityName = "完美",
		group = 0,
		levelMax = 5,
		score = 400,
		special = true,
		show = true,
		src = "任意卡包都有概率获得",
		desc = "玩家有概率免疫一次【透视弱点】的怪物的致命伤害，CD{0}秒",
		descShort = "玩家有概率免疫一次【透视弱点】的怪物的致命伤害，CD{0}秒",
		attrs = {
			{
				id = 910,
				name = "【通用无符号整数】",
				active = false,
				fmtOnly = true,
			},
		},
		levels = {
			{
				lv = 0,
				params = { 0, 0 },
				text = "玩家有概率免疫一次【透视弱点】的怪物的致命伤害，CD0秒",
			},
			{
				lv = 1,
				params = { 180, 0.5 },
				text = "玩家有概率免疫一次【透视弱点】的怪物的致命伤害，CD180秒",
			},
			{
				lv = 2,
				params = { 158, 0.625 },
				text = "玩家有概率免疫一次【透视弱点】的怪物的致命伤害，CD158秒",
			},
			{
				lv = 3,
				params = { 135, 0.75 },
				text = "玩家有概率免疫一次【透视弱点】的怪物的致命伤害，CD135秒",
			},
			{
				lv = 4,
				params = { 112, 0.875 },
				text = "玩家有概率免疫一次【透视弱点】的怪物的致命伤害，CD112秒",
			},
			{
				lv = 5,
				params = { 90, 1 },
				text = "玩家有概率免疫一次【透视弱点】的怪物的致命伤害，CD90秒",
			},
		},
		descSuper = "玩家有概率免疫一次【透视弱点】的怪物造成的致命伤害，{0}秒内最多触发一次。<br>（无法免疫＞300点以上的伤害）",
		tagIds = { 4, 11 },
		tags = { "枪械伤害", "【弱点暴露】" },
		upgrade = {
			{
				idx = 1,
				mat = {
					{
						tagId = 5,
						tag = "生化",
						quality = 2,
						qualityName = "精致",
						num = 2,
						name = "生化·精致",
					},
				},
				powder = {
					id = 16,
					name = "激化晶体",
					num = 60,
				},
				money = {
					id = 14,
					name = "联合币",
					num = 20000,
				},
			},
			{
				idx = 2,
				mat = {
					{
						tagId = 5,
						tag = "生化",
						quality = 3,
						qualityName = "卓越",
						num = 2,
						name = "生化·卓越",
					},
				},
				powder = {
					id = 16,
					name = "激化晶体",
					num = 120,
				},
				money = {
					id = 14,
					name = "联合币",
					num = 50000,
				},
			},
			{
				idx = 3,
				mat = {
					{
						tagId = 5,
						tag = "生化",
						quality = 3,
						qualityName = "卓越",
						num = 3,
						name = "生化·卓越",
					},
				},
				powder = {
					id = 16,
					name = "激化晶体",
					num = 240,
				},
				money = {
					id = 14,
					name = "联合币",
					num = 80000,
				},
			},
			{
				idx = 4,
				mat = {
					{
						tagId = 5,
						tag = "生化",
						quality = 4,
						qualityName = "完美",
						num = 2,
						name = "生化·完美",
					},
				},
				powder = {
					id = 16,
					name = "激化晶体",
					num = 480,
				},
				money = {
					id = 14,
					name = "联合币",
					num = 120000,
				},
			},
		},
		powderDust = {
			{
				id = 16,
				name = "激化晶体",
				num = 60,
			},
			{
				id = 16,
				name = "激化晶体",
				num = 120,
			},
			{
				id = 16,
				name = "激化晶体",
				num = 240,
			},
			{
				id = 16,
				name = "激化晶体",
				num = 360,
			},
			{
				id = 16,
				name = "激化晶体",
				num = 480,
			},
		},
		packs = {
			{
				id = 4103301,
				name = "芯元气运礼盒",
				weight = 6,
				total = 1000,
				fixed = false,
				rate = 0.006,
			},
		},
	},
}
