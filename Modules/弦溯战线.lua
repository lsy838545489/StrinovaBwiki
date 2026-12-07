-- 模块:弦溯战线
-- 《卡拉彼丘》「弦溯战线」搜打撤模式 · 物品图鉴 / 配件图鉴
--
-- 完整说明（调用方式、数据来源、字段口径、卡片参数对照表、维护须知）
-- 见 [[模块:弦溯战线/doc]]
--
-- 本模块只做一件事：取数 + 拼卡片参数，交给 gallerygrid 渲染成卡片。
--   · 卡片结构与样式 → [[模板:Gallerygrid/弦溯战线物品]] / [[模板:Gallerygrid/弦溯战线配件]]
--   · 筛选 + 排序     → [[Widget:CardSelectGallery]]
--   模块不产出任何 HTML、CSS 或脚本。
--
-- 用法：
--   {{#invoke:弦溯战线|图鉴}}          物品图鉴
--   {{#invoke:弦溯战线|配件图鉴}}      配件图鉴
--   {{#invoke:弦溯战线|图鉴|隐藏计数=1}}
--
-- 注意：本模式的品质编号与主游戏不同，不能复用 模块:卡拉彼丘.qualityNumToName
--   主游戏：5 = 传说、8 = 臻藏
--   弦溯战线：5 = 臻藏、6 = 传说（见 SECItemQualityRes）

local p = {}

local format = string.format

-- ================= 基础配置 =================

-- 卡片模板（模板:Gallerygrid/弦溯战线物品）
local CARD_TEMPLATE = "弦溯战线物品"
-- 网格容器额外类名：模板内 CSS 用它限定列数，不影响同页其他 gallerygrid
local GRID_CLASS = "sec-gallery"
-- gallerygrid 的卡片参数分隔符（不可与内容冲突，已在导出侧校验）
local ARG_SEP = "::"
-- 物品图标命名约定（图标由 wiki 侧按 id 取用，导出数据不含图标字段）
local ICON_PATTERN = "弦溯战线图标_%d.png"

-- 官方商店名（游戏字符串表 ST_SECShop.SupplyDepot = 物资中心；
-- 玩家交易行是 ST_SECShop.TradeHouse = 自由商会，别混用）
local SHOP_NAME = "物资中心"

-- 价格换算提示：四个图鉴页共用（价格走 money_text，超过 1 万会换算并四舍五入）
local PRICE_NOTE = '<div class="sec-price-note">价格超过 1 万时以「万 / 亿」换算显示；显示值经过四舍五入，可能与原始数值存在细微差异。</div>'

-- 品质编号 → 名称（弦溯战线口径）
local QUALITY_NAME = {
	[1] = "优秀",
	[2] = "精致",
	[3] = "卓越",
	[4] = "完美",
	[5] = "臻藏",
	[6] = "传说",
}

-- ================= 取数与工具 =================

-- 深拷贝为普通 Lua 表
-- mw.loadData 返回的是只读代理表：`#`、`ipairs`、`table.concat` 都不认它（# 恒为 0），
-- 必须先转成普通表，后续的排序/拼接才能正常工作
local function deep_copy(value, depth)
	depth = depth or 0
	if type(value) ~= "table" or depth > 8 then
		return value
	end
	local out = {}
	for k, v in pairs(value) do
		out[k] = deep_copy(v, depth + 1)
	end
	return out
end

-- 最近一次加载失败的原因，供 调试=1 时排查
local last_load_error = nil
local function load_data(candidates)
	candidates = candidates or { "模块:弦溯战线/物品Data", "模块:SECItem" }
	last_load_error = nil
	local errs = {}
	for _, name in ipairs(candidates) do
		local ok, raw = pcall(mw.loadData, name)
		if ok and type(raw) == "table" then
			local data = deep_copy(raw)
			if #data > 0 then
				return data
			end
			errs[#errs + 1] = name .. ": 表为空"
		else
			errs[#errs + 1] = name .. ": " .. tostring(raw)
		end
	end
	last_load_error = table.concat(errs, "；")
	return {}
end

-- 数值格式化：整数不带小数点，小数最多一位（4200 → 4200、21.6 → 21.6）
local function num_text(v)
	local n = tonumber(v) or 0
	if n == math.floor(n) then
		return format("%d", n)
	end
	return (format("%.1f", n):gsub("%.0$", ""))
end

-- 价值 / 售价友好化：不加千位分隔，过万换算成「万 / 亿」
--   5330812 → 533万、30000 → 3万、33600 → 3.4万、1200 → 1200
--   只有价值 / 售价用它；重量（单位克）走 num_text，避免同页「4800」与「1.4万」混排
local function money_text(n)
	local v = math.floor(tonumber(n) or 0)
	if v >= 100000000 then
		local yi = v / 100000000
		if yi == math.floor(yi) then
			return format("%d亿", math.floor(yi))
		end
		return (format("%.1f", yi):gsub("%.0$", "")) .. "亿"
	end
	if v >= 10000 then
		if v % 10000 == 0 then
			return format("%d万", math.floor(v / 10000))
		end
		if v >= 1000000 then
			return format("%d万", math.floor(v / 10000 + 0.5))
		end
		return (format("%.1f", v / 10000):gsub("%.0$", "")) .. "万"
	end
	return format("%d", v)
end

-- 价值文本：源数据缺失（无交易行参考价）时不显示
local function value_text(v)
	if not v or tonumber(v) <= 0 then
		return ""
	end
	return "价值 " .. money_text(v)
end

-- 品质标签：按本模式编号先翻成名称，再交给站点的「稀有度标签」模板，
-- 避免 5 被站点的通用表渲染成「传说」
--   注：卡片上已不再显示品质徽章（边框色已能区分品质），此函数暂未调用；
--   若日后要恢复徽章，把下面 cells 里的 "" 换回 quality_badge(frame, .quality) 即可。
local function quality_badge(frame, quality)
	local name = QUALITY_NAME[tonumber(quality) or 0]
	if not name then
		return tostring(quality)
	end
	return frame:expandTemplate { title = "稀有度标签", args = { name } }
end

-- 卡片描述：完整展示，不截断
--   换行统一转 <br>（数据里已转好，这里兜底），竖线转全角以免打断模板参数
local function desc_text(desc)
	if not desc or desc == "" then
		return ""
	end
	local s = desc:gsub("\r\n", "\n"):gsub("\n", "<br>"):gsub("|", "｜")
	s = s:gsub("^%s+", ""):gsub("%s+$", "")
	return s
end

-- ================= 卡片参数拼装 =================
-- gallerygrid 的约定：第 1 段进 {{{filename}}}，其后第 N 段进 {{{N-1}}}。
-- 下面是 26 段参数，逐段对照表见 [[模块:弦溯战线/doc#items-params]]。
-- 卡片分两行：数值行放数值、标签行放标签（与配件卡保持一致）
--   数值行 sec-card-stats：占格 · 重量 · 售价 · 搜刮耗时 · 堆叠 · 消耗品效果
--   标签行 sec-card-tags：分类 · 标签 · 用途 · 流通
-- 排序所需的原始值（sortId / value / rate / weight / searchTime / id）一并写进卡片的
-- data-sort-* 属性，名次由脚本现算，模块不需要预处理
local function card_args(frame, item)
	-- 材料标签：全部统一进一个标签元素（段 10），不再区分「贵重」与「其它」。
	-- 段内用逗号分隔，因为筛选脚本按 "," 拆分 data-param3；展示时模板再换回顿号。
	local tag_text = ""
	if item.tags and #item.tags > 0 then
		tag_text = table.concat(item.tags, ",")
	end

	-- 搜刮耗时：原始值单位是厘秒（100 = 1.00 秒），展示换算成秒
	local search_text = ""
	if item.searchTime and item.searchTime > 0 then
		search_text = format("搜刮 %.2fs", item.searchTime / 100)
	end

	-- 系统售价（与交易行参考价 value 区分）
	local price_text = ""
	if item.price and item.price > 0 then
		price_text = "售价 " .. money_text(item.price)
	end

	-- 堆叠：上限为 1 时没有信息量，不显示
	local stack_text = ""
	if item.stackable and (item.stackMax or 1) > 1 then
		stack_text = "可叠 " .. tostring(item.stackMax)
	end

	-- 出现率 / 常见容器
	local rate_text, best_text = "", ""
	if item.loot and item.loot.rate and item.loot.rate > 0 then
		local v = item.loot.rate * 100
		rate_text = (v >= 1) and format("%.2f%%", v) or format("%.3f%%", v)
		best_text = item.loot.best or ""
	end

	-- 用途
	local usage_text = ""
	if item.usages then
		local names = {}
		for _, u in ipairs(item.usages) do
			if u.title and u.title ~= "" then
				table.insert(names, u.title)
			end
		end
		usage_text = table.concat(names, "、")
	end

	-- 流通：只标注少见情况，避免 150+ 张卡都挂一个「可交易」
	local flow_text = ""
	if item.npcBuy then
		flow_text = SHOP_NAME .. "在售"
	elseif item.tradable == false then
		flow_text = "不可交易"
	end

	-- 消耗品效果
	local consume_text = ""
	if item.consumable then
		local parts = {}
		local c = item.consumable
		if (c.armorAdd or 0) > 0 then table.insert(parts, "回甲 " .. c.armorAdd) end
		if (c.hpAdd or 0) > 0 then table.insert(parts, "回血 " .. c.hpAdd) end
		if (c.castTime or 0) > 0 then
			table.insert(parts, format("使用 %.1fs", c.castTime / 1000))
		end
		consume_text = table.concat(parts, " ")
	end

	-- 可出容器数：与「常见于」配套，说明后者是这么多个容器里的最高值
	local loot_count = ""
	if item.loot and item.loot.containers then
		loot_count = tostring(item.loot.containers)
	end

	local cells = {
		-- icon 是贴图编号（多数等于 id，少数共用贴图），取不到就退回 id
		"File:" .. format(ICON_PATTERN, item.icon or item.id),
		"", -- 品质徽章：卡片上不显示（边框色已区分品质），此处留空占位以保持参数位不变
		item.name or "",
		value_text(item.value),
		desc_text(item.desc),
		tostring(tonumber(item.quality) or 0),
		item.typeName3 or "",
		(item.sizeW and item.sizeH and item.sizeW > 0)
			and format("%d×%d", item.sizeW, item.sizeH) or "",
		(item.weight and item.weight > 0)
			and ("重量 " .. num_text(item.weight)) or "",
		tag_text,
		item.typeName or "",
		tostring(item.sortId or 0),
		tostring(item.value or 0),
		tostring((item.loot and item.loot.rate) or 0),
		tostring(item.weight or 0),
		tostring(item.searchTime or 0),
		tostring(item.id or 0),
		search_text,
		price_text,
		stack_text,
		rate_text,
		best_text,
		"",                                  -- 23 其它标签位：物品卡已并入段 10（枪械卡放弹种、防具卡放「防具」）
		usage_text,
		flow_text,
		consume_text,
		loot_count,                          -- 26 可出容器数（模板里跟在「常见于」后面）
	}

	return table.concat(cells, ARG_SEP)
end

-- ================= 配件图鉴 =================
-- 配件卡片模板（模板:Gallerygrid/弦溯战线配件）
local ATT_CARD_TEMPLATE = "弦溯战线配件"
-- 网格容器额外类名（与物品图鉴分开，互不影响）
local ATT_GRID_CLASS = "sec-att-gallery"

-- 配件卡片参数拼装
-- 同样是第 1 段进 filename、其后第 N 段进 {{{N-1}}}，共 21 段；
-- 逐段对照表见 [[模块:弦溯战线/doc#att-params]]
local function att_card_args(frame, att)
	local compat = att.compat or {}

	-- 适用枪种 + 弹种
	local compat_text = ""
	local weapon_types = compat.weaponTypes or {}
	local ammo_types = compat.ammoTypes or {}
	if #weapon_types > 0 then
		compat_text = "适用 " .. table.concat(weapon_types, "、")
		if #ammo_types > 0 then
			compat_text = compat_text .. "（" .. table.concat(ammo_types, "、") .. "）"
		end
	end

	-- 细分效果：数据里已是「参数名 ±N%」的自解释字符串，逐行展示
	local detail_text = ""
	if att.detail and #att.detail > 0 then
		detail_text = table.concat(att.detail, "<br>")
	end

	-- 弹匣扩容
	local ammo_text = ""
	if att.ammo and #att.ammo > 0 then
		local parts = {}
		for _, a in ipairs(att.ammo) do
			table.insert(parts, a.name .. " +" .. tostring(a.add) .. "发")
		end
		ammo_text = table.concat(parts, "、")
	end

	-- 占格 / 重量 / 售价 / 搜刮耗时
	local size_text = ""
	if att.sizeW and att.sizeH and att.sizeW > 0 then
		size_text = format("%d×%d", att.sizeW, att.sizeH)
	end
	local weight_text = ""
	if att.weight and att.weight > 0 then
		weight_text = "重量 " .. num_text(att.weight)
	end
	local price_text = ""
	if att.price and att.price > 0 then
		price_text = "售价 " .. money_text(att.price)
	end
	local search_text = ""
	if att.searchTime and att.searchTime > 0 then
		search_text = format("搜刮 %.2fs", att.searchTime / 100)
	end

	-- 流通与废弃：只标注少见情况
	local flow_text = ""
	if att.tradable == false then
		flow_text = "不可交易"
	end
	if att.deprecated then
		flow_text = (flow_text ~= "" and (flow_text .. " / ") or "") .. "已废弃"
	end

	local cells = {
		"File:" .. format(ICON_PATTERN, att.icon or att.id),
		"", -- 品质徽章：卡片上不显示（边框色已区分品质），此处留空占位以保持参数位不变
		att.name or "",
		value_text(att.value),
		desc_text(att.desc),
		tostring(tonumber(att.quality) or 0),
		att.typeName3 or "",
		compat_text,
		detail_text,
		ammo_text,
		size_text,
		weight_text,
		price_text,
		search_text,
		att.sources or "",
		flow_text,
		tostring(att.sortId or 0),
		tostring(att.value or 0),
		tostring(att.weight or 0),
		tostring(att.searchTime or 0),
		tostring(att.id or 0),
	}

	return table.concat(cells, ARG_SEP)
end

-- ================= 枪械图鉴 / 防具图鉴 =================
-- 两者复用同一张卡片模板（模板:Gallerygrid/弦溯战线物品），只是把
-- 「占格 / 重量 / 售价 / 搜刮 / 堆叠 / 效果」那 6 个数值位换成各自的专有数值。
-- 新增的排序键（卡片模板里的 data-sort-dmg / -armor / -hp）追加在第 27~29 段。

-- 装备品质名（主游戏口径，5 = 传说、8 = 臻藏；与物资的 SECItemQualityRes 编号不同）
local EQ_QUALITY_NAME = {
	[1] = "优秀", [2] = "精致", [3] = "卓越", [4] = "完美",
	[5] = "传说", [6] = "传说", [8] = "臻藏",
}

local EQ_GRID_WEAPON = "sec-weapon-gallery"
local EQ_GRID_ARMOR = "sec-armor-gallery"

-- 枪械卡片：180 件（30 把枪 × 6 品质档）
local function weapon_card_args(frame, w)
	local wp = w.weapon or {}
	local props = wp.props or {}
	local function chip(label, key, suffix)
		if props[key] == nil then
			return ""
		end
		return label .. " " .. num_text(props[key]) .. (suffix or "")
	end

	local rate_text, best_text = "", ""
	if w.loot and w.loot.rate and w.loot.rate > 0 then
		local v = w.loot.rate * 100
		rate_text = (v >= 1) and format("%.2f%%", v) or format("%.3f%%", v)
		best_text = w.loot.best or ""
	end

	local flow_text = ""
	if w.npcBuy then
		flow_text = SHOP_NAME .. "在售"
	elseif w.tradable == false then
		flow_text = "不可交易"
	end

	local cost = {}
	if w.price and w.price > 0 then table.insert(cost, "售价 " .. money_text(w.price)) end
	if w.searchTime and w.searchTime > 0 then
		table.insert(cost, format("搜刮 %.2fs", w.searchTime / 100))
	end

	-- 可出容器数（同物品卡：说明「常见于」是这么多容器里的最高值）
	local loot_count = ""
	if w.loot and w.loot.containers then
		loot_count = tostring(w.loot.containers)
	end

	local cells = {
		"File:" .. format(ICON_PATTERN, w.icon or w.id),
		"",
		w.name or "",
		value_text(w.value),
		desc_text(w.desc),
		tostring(tonumber(w.quality) or 0),
		wp.weaponType or "",
		chip("伤害", "Damage"),
		chip("射速", "AttackSpeed"),
		"",                                  -- 贵重标签位
		wp.weaponType or "",                 -- data-param1：枪种
		tostring(w.sortId or 0),
		tostring(w.value or 0),
		tostring((w.loot and w.loot.rate) or 0),
		tostring(w.weight or 0),
		tostring(w.searchTime or 0),
		tostring(w.id or 0),
		chip("散射控制", "Scattering"),
		(wp.ammoNum and wp.ammoNum > 0) and ("弹匣 " .. tostring(wp.ammoNum) .. " 发") or "",
		chip("后坐力控制", "GunRecoil"),
		rate_text,
		best_text,
		wp.ammoType or "",
		table.concat(cost, " · "),
		flow_text,
		chip("操控速度", "HandlingSpeed"),
		loot_count,                          -- 26 可出容器数
		tostring(props.Damage or 0),          -- 27 data-sort-dmg
		"",
		"",
		EQ_QUALITY_NAME[tonumber(w.quality) or 0] or "",  -- 30 品质文字标
	}

	return table.concat(cells, ARG_SEP)
end

-- 防具卡片：16 件（3 套超弦装甲 × 5 品质档 + 适应性 Q1）
local function armor_card_args(frame, a)
	local ar = a.armor or {}

	local function pair(label, v, suffix)
		if not v or tonumber(v) == 0 then
			return ""
		end
		return label .. " " .. num_text(v) .. (suffix or "")
	end

	local rate_text, best_text = "", ""
	if a.loot and a.loot.rate and a.loot.rate > 0 then
		local v = a.loot.rate * 100
		rate_text = (v >= 1) and format("%.2f%%", v) or format("%.3f%%", v)
		best_text = a.loot.best or ""
	end

	local flow_text = ""
	if a.npcBuy then
		flow_text = SHOP_NAME .. "在售"
	elseif a.tradable == false then
		flow_text = "不可交易"
	end

	local size_text = ""
	if a.sizeW and a.sizeH and a.sizeW > 0 then
		size_text = format("占格 %d×%d", a.sizeW, a.sizeH)
	end

	-- 可出容器数（同上）
	local loot_count = ""
	if a.loot and a.loot.containers then
		loot_count = tostring(a.loot.containers)
	end

	local cells = {
		"File:" .. format(ICON_PATTERN, a.icon or a.id),
		"",
		a.name or "",
		value_text(a.value),
		desc_text(a.desc),
		tostring(tonumber(a.quality) or 0),
		a.typeName3 or "",
		pair("护甲", ar.armor),
		pair("生命", ar.health),
		"",                                  -- 贵重标签位
		a.name or "",                        -- data-param1：套装
		tostring(a.sortId or 0),
		tostring(a.value or 0),
		tostring((a.loot and a.loot.rate) or 0),
		tostring(a.weight or 0),
		tostring(a.searchTime or 0),
		tostring(a.id or 0),
		size_text,
		pair("对怪物减伤", ar.pveDefense),
		(a.weight and a.weight > 0) and ("重量 " .. num_text(a.weight)) or "",
		rate_text,
		best_text,
		"防具",
		"",
		flow_text,
		"",
		loot_count,                          -- 26 可出容器数
		"",
		tostring(ar.armor or 0),              -- 28 data-sort-armor
		tostring(ar.health or 0),             -- 29 data-sort-hp
		EQ_QUALITY_NAME[tonumber(a.quality) or 0] or "",  -- 30 品质文字标
	}

	return table.concat(cells, ARG_SEP)
end

-- 通用渲染：排序 → 拼参数 → 交给 gallerygrid
local function render_cards(frame, data, tpl, grid, builder, unit)
	if #data == 0 then
		return '<div class="error">弦溯战线数据缺失，请检查对应的数据子页。</div>'
	end
	table.sort(data, function(a, b)
		if (a.sortId or 0) == (b.sortId or 0) then
			return (a.id or 0) < (b.id or 0)
		end
		return (a.sortId or 0) < (b.sortId or 0)
	end)
	local tpl_args = { template = tpl, class = grid, gap = "1.25rem 1rem" }
	for i, row in ipairs(data) do
		tpl_args[i] = builder(frame, row)
	end
	local body = frame:expandTemplate { title = "gallerygrid", args = tpl_args }
	if frame.args["隐藏计数"] == "1" then
		return body
	end
	return format("共 '''%d''' %s（可按上方条件筛选与排序）\n%s\n%s", #data, unit, PRICE_NOTE, body)
end


-- 全物品输出
-- 参数：隐藏计数=1 时不输出顶部计数行
-- ================= 对外接口 =================

p["图鉴"] = function(frame)
	local args = frame.args
	local data = load_data()
	if #data == 0 then
		local tip = "弦溯战线物品数据缺失，请检查 [[模块:弦溯战线/物品Data]]。"
		if args["调试"] == "1" and last_load_error then
			tip = tip .. "（" .. last_load_error .. "）"
		end
		return '<div class="error">' .. tip .. "</div>"
	end

	-- 输出顺序固定为游戏内展示序，这也是页面上的「默认」排序；
	-- 其余维度由 [[Widget:CardSelectGallery]] 按卡片的 data-sort-* 现算
	table.sort(data, function(a, b)
		if (a.sortId or 0) == (b.sortId or 0) then
			return (a.id or 0) < (b.id or 0)
		end
		return (a.sortId or 0) < (b.sortId or 0)
	end)

	local tpl_args = {
		template = CARD_TEMPLATE,
		class = GRID_CLASS,
		gap = "1.25rem 1rem",
	}
	for i, item in ipairs(data) do
		tpl_args[i] = card_args(frame, item)
	end

	local body = frame:expandTemplate { title = "gallerygrid", args = tpl_args }

	if args["隐藏计数"] == "1" then
		return body
	end
	return format("共 '''%d''' 件物品（可按上方条件筛选与排序）\n%s\n%s", #data, PRICE_NOTE, body)
end

-- 配件图鉴（枪械配件，137 条；废弃与占位条目已在导出侧剔除）
-- 参数：隐藏计数=1 时不输出顶部计数行
p["配件图鉴"] = function(frame)
	local args = frame.args
	local data = load_data({ "模块:弦溯战线/配件Data", "模块:SECAttachment" })
	if #data == 0 then
		local tip = "弦溯战线配件数据缺失，请检查 [[模块:弦溯战线/配件Data]]。"
		if args["调试"] == "1" and last_load_error then
			tip = tip .. "（" .. last_load_error .. "）"
		end
		return '<div class="error">' .. tip .. "</div>"
	end

	-- 顺序 = 游戏内图鉴顺序（sortId 1~145，中间有空号、109 由 4 件共用；
	-- 与物品图鉴同一套默认序逻辑：先 sortId，再 id 兜底）
	table.sort(data, function(a, b)
		if (a.sortId or 0) == (b.sortId or 0) then
			return (a.id or 0) < (b.id or 0)
		end
		return (a.sortId or 0) < (b.sortId or 0)
	end)

	local tpl_args = {
		template = ATT_CARD_TEMPLATE,
		class = ATT_GRID_CLASS,
		gap = "1.25rem 1rem",
	}
	for i, att in ipairs(data) do
		tpl_args[i] = att_card_args(frame, att)
	end

	local body = frame:expandTemplate { title = "gallerygrid", args = tpl_args }

	if args["隐藏计数"] == "1" then
		return body
	end
	return format("共 '''%d''' 件配件（可按上方条件筛选与排序）\n%s\n%s", #data, PRICE_NOTE, body)
end

-- 枪械图鉴（180 件：30 把枪 × 6 品质档）
p["枪械图鉴"] = function(frame)
	local data = load_data({ "模块:弦溯战线/枪械Data" })
	return render_cards(frame, data, CARD_TEMPLATE, EQ_GRID_WEAPON, weapon_card_args, "把枪械")
end

-- 防具图鉴（16 件：3 套超弦装甲 × 5 品质档 + 适应性 Q1）
p["防具图鉴"] = function(frame)
	local data = load_data({ "模块:弦溯战线/防具Data" })
	return render_cards(frame, data, CARD_TEMPLATE, EQ_GRID_ARMOR, armor_card_args, "件防具")
end

return p
--<noinclude>'''本模块的完整说明（调用方式、字段口径、卡片参数对照表、维护须知）见 [[模块:弦溯战线/doc]]。'''</noinclude>