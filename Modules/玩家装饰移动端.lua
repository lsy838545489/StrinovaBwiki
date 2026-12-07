local p = {}

local format = string.format

local strinova = require("模块:卡拉彼丘")
local get_ways_module = require("模块:获得方式")

-- ================= 辅助函数 =================
-- 稀有度标签
local function rarity_tag(frame, quality, name)
	return format('<span class="badge rounded-pill" data-quality="%s">%s</span>', quality or 1, name or '')
end

-- 通用卡片样式
local function build_style(frame, name, quality, get, desc, file)
	return "File:" .. file .. "::"
		.. rarity_tag(frame, quality, name) .. "::"
		.. (desc or '') .. "::"
		.. strinova.array_to_ul(get)
end

-- 载具外观卡片样式（在通用结构上追加“外观效果”字段）
-- 第 7 个参数 spdesc 由 generate_gallery_args 额外传入
local function build_vehicle_skin_style(frame, name, quality, get, desc, file, spdesc)
	return "File:" .. file .. "::"
		.. rarity_tag(frame, quality, name) .. "::"
		.. (desc or '') .. "::"
		.. (spdesc or '') .. "::"
		.. strinova.array_to_ul(get)
end

-- 通用生成 GalleryGrid 参数的函数
-- @param frame: 框架对象
-- @param data: 数据表
-- @param filterStr: 过滤关键词 (可选)
-- @param options: 配置项 (itemType, widths, heights, gap, filePattern, styleFunc, template, class, isExact)
local function generate_gallery_args(frame, data, filterStr, options)
	options = options or {}
	local itemType = options.itemType
	-- 如果没有配置 isExact，则默认采用局部匹配（false）
	local isExact = (options.isExact ~= nil) and options.isExact or false

	local args = {
		template = options.template or 'PlayerDecoration',
		class = options.class or 'player-decoration',
		widths = options.widths or nil,
		heights = options.heights or nil,
		gap = options.gap or '16px',
	}

	-- 构建反向索引匹配 Set（如果有筛选词）
	local idSet = nil
	if filterStr and filterStr ~= "" and itemType then
		local targetIds = get_ways_module.getIdsByWay(itemType, filterStr, isExact)
		if #targetIds == 0 then
			return nil -- 代表筛选无匹配项
		end
		idSet = {}
		for _, id in ipairs(targetIds) do
			idSet[id] = true
		end
	end

	-- 提取并按 ID 排序，保证遍历输出顺序稳定
	local sortedList = {}
	for _, items in pairs(data) do
		if not idSet or (items.id and idSet[items.id]) then
			table.insert(sortedList, items)
		end
	end

	if #sortedList == 0 then
		return nil
	end

	table.sort(sortedList, function(a, b)
		return (a.id or 0) < (b.id or 0)
	end)

	-- 默认为标准样式构建函数
	local styleFunc = options.styleFunc or build_style

	for _, items in ipairs(sortedList) do
		-- 动态获取途径数据（实现机器数据与手写途径解耦）
		local getWays = items.get
		if itemType and items.id then
			getWays = get_ways_module.getWays(itemType, items.id)
		end

		-- 处理文件名：优先使用传入的 filePattern 格式化，否则使用 items.file
		local file = items.file
		if options.filePattern and items.id then
			file = format(options.filePattern, items.id)
		end

		local entry = styleFunc(frame, items.name, items.quality, getWays, items.desc, file, items.spdesc)
		table.insert(args, entry)
	end

	return args
end


-- ================= 主要展示页面函数 =================

p["喷漆移动端"] = function (frame)
	local data = mw.loadData("模块:玩家装饰移动端/DecalData")
	local args = generate_gallery_args(frame, data, frame.args[1], {
		itemType = 'DecalMobile',
		filePattern = '喷漆移动端_%d.png',
	})
	if not args then return "暂无符合该获得途径的喷漆" end
	return frame:expandTemplate { title = 'gallerygrid', args = args }
end

p["勋章移动端"] = function (frame)
	local data = mw.loadData("模块:玩家装饰移动端/BadgeData")
	local args = generate_gallery_args(frame, data, frame.args[1], {
		itemType = 'BadgeMobile',
		filePattern = '勋章移动端_%d.png',
	})
	if not args then return "暂无符合该获得途径的勋章" end
	return frame:expandTemplate { title = 'gallerygrid', args = args }
end

p["头像框移动端"] = function (frame)
	local data = mw.loadData("模块:玩家装饰移动端/HeadFrameData")
	local args = generate_gallery_args(frame, data, frame.args[1], {
		itemType = 'HeadFrameMobile',
		filePattern = '头像框移动端_%d.png',
	})
	if not args then return "暂无符合该获得途径的头像框" end
	return frame:expandTemplate { title = 'gallerygrid', args = args }
end

p["聊天气泡移动端"] = function (frame)
	local data = mw.loadData("模块:玩家装饰移动端/ChatBubblesData")
	local args = generate_gallery_args(frame, data, frame.args[1], {
		heights = '200px',
		itemType = 'ChatBubblesMobile',
		filePattern = '聊天气泡移动端_%d.png',
	})
	if not args then return "暂无符合该获得途径的聊天气泡" end
	return frame:expandTemplate { title = 'gallerygrid', args = args }
end

p["载具外观移动端"] = function (frame)
	local data = mw.loadData("模块:玩家装饰移动端/VehicleSkinData")
	local args = generate_gallery_args(frame, data, frame.args[1], {
		itemType = 'VehicleSkinMobile',
		template = 'VehicleSkin',
		class = 'vehicle-skin',
		gap = '1.5rem 3rem',
		widths = '300px',
		heights = '200px',
		filePattern = '载具外观_%d.png',
		styleFunc = build_vehicle_skin_style,
	})
	if not args then return "暂无符合该获得途径的载具外观" end
	return frame:expandTemplate { title = 'gallerygrid', args = args }
end

p["按键外观移动端"] = function (frame)
	local data = mw.loadData("模块:玩家装饰移动端/HudSkinData")
	local args = generate_gallery_args(frame, data, frame.args[1], {
		itemType = 'HudSkinMobile',
		filePattern = '按键外观移动端_%d.png',
	})
	if not args then return "暂无符合该获得途径的按键外观" end
	return frame:expandTemplate { title = 'gallerygrid', args = args }
end


-- ================= 大图子页面函数 =================

p["喷漆大图移动端"] = function (frame)
	local data = mw.loadData("模块:玩家装饰移动端/DecalData")
	local resultList = {}

	for _, items in pairs(data) do
		local file = format('喷漆移动端_L_%d.png', items.id)
		local html = format("%s|'''<big>%s</big>'''", file, items.name)
		table.insert(resultList, html)
	end
	local result = table.concat(resultList, "\n")
	return frame:preprocess('<gallery mode="nolines" widths=200px heights=200px>\n'..result..'\n</gallery>')
end

return p