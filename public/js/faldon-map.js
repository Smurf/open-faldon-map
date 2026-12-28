var spawnData = new Array();
var monsterData = new Array();
var monsterById = {};
var spawnCountByMonster = {};
var spawnMapsByMonster = {};
var portalData = new Array();

var mapWidth = 16384;
var mapHeight = 8192;
var app;
// Tile aspect ratio = 1:4
// tile height = (mapheight/512)/2
// tileWidth = (mapWidth/512)/2
var tileHeight = 4; // Y is halved relative to the renderer's sy step 8 (owner-verified alignment in browser)
var tileWidth = 16;

var osConfig, anno, viewer, db = {};
var selectedMob;
var DEFAULT_MAP = "7";
var currentMap = DEFAULT_MAP;
var ALL_SPAWNS = -1;
// MobType of -vendor- NPCs. A vendor spawn's Faldonpedia NPC id is
// its 1-based order among the MobType-10 rows of monster-spawns.txt
// -- the same numbering spawns-scraper.py assigns npc_locations.id.
var VENDOR_MONSTER_ID = 10;

// Portal markers sat one tile down-right (+x axis) of their features;
// shift portal source/destination points by -1 tile in x (JS only,
// the warp files' coordinates are untouched).
var PORTAL_TILE_OFFSET_X = -1;

// Iso-project a tile to viewport coords (same math as drawSpawns),
// plus the pixel coords used for distance-to-center comparisons.
function tileToViewport(x, y) {
    var sx = (x - y) * tileWidth + mapWidth / 2 + tileWidth;
    var sy = (x + y) * tileHeight + tileHeight;
    return { vx: sx / mapWidth, vy: sy / mapHeight, sx: sx, sy: sy };
}

// Spawn of monsterId on mapNr closest (in map-image pixels) to the
// center of the map, or null if the monster has no spawn there.
// The center is the projected middle tile (256,256) -- viewport
// (0.5, 0.25) -- not the image center (0.5, 0.5), which in this
// iso projection is the bottom corner tile (512,512).
function findClosestSpawnToCenter(mapNr, monsterId) {
    var center = tileToViewport(256, 256);
    var best = null;
    for (var i = 0; i < spawnData.length; i++) {
        var spawn = spawnData[i];
        if (spawn.map != mapNr || spawn.monster != monsterId) continue;
        var p = tileToViewport(parseInt(spawn.x), parseInt(spawn.y));
        var dx = p.sx - center.sx, dy = p.sy - center.sy;
        var dist = dx * dx + dy * dy;
        if (!best || dist < best.dist) {
            best = { spawn: spawn, vx: p.vx, vy: p.vy, dist: dist };
        }
    }
    return best;
}

// Center the viewport on that spawn, zooming to at least 2x the
// home (fit-to-page) zoom if currently zoomed out further than that.
function centerOnClosestSpawn(mapNr, monsterId) {
    if (!monsterId || monsterId == ALL_SPAWNS) return false;
    var best = findClosestSpawnToCenter(mapNr, monsterId);
    if (!best || !viewer || !viewer.viewport) return false;
    var vp = viewer.viewport;
    var point = new OpenSeadragon.Point(best.vx, best.vy);
    var homeZoom = vp.getHomeZoom ? vp.getHomeZoom() : 1;
    var targetZoom = Math.max(vp.getZoom ? vp.getZoom() : homeZoom, homeZoom * 2);
    vp.zoomTo(targetZoom, point, true);
    vp.panTo(point, true);
    return true;
}
function mapsWithMonster(monsterId) {
    var maps = [];
    for (var i = 0; i < spawnData.length; i++) {
        var spawn = spawnData[i];
        if (spawn.monster == monsterId && !maps.includes(spawn.map)) {
            maps.push(spawn.map);
        }
    }
    return maps;
}

function renderMapPills() {
    var holder = document.getElementById("map_pills");
    if (!holder) return;
    var mapsWithMob = selectedMob > 0 ? mapsWithMonster(selectedMob) : [];
    var html = '';
    for (var i = 1; i <= 9; i++) {
        var cls = "map-pill";
        if (String(currentMap) === String(i)) cls += " active";
        if (mapsWithMob.includes(String(i))) cls += " has-mob";
        html += `<button type="button" class="${cls}" data-map="${i}" aria-pressed="${String(currentMap) === String(i)}">Map ${i}</button>`;
    }
    holder.innerHTML = html;
}

function setSelectionStatus() {
    var el = document.getElementById("selection_status");
    if (!el) return;
    var selectedId = parseInt(selectedMob, 10);
    if (!selectedId) {
        el.textContent = "No monster selected";
    } else if (selectedId < 0) {
        el.textContent = "Showing all spawns";
    } else {
        var info = monsterById[selectedMob];
        var name = info ? info.name : "Monster #" + selectedMob;
        var count = spawnCountByMonster[selectedMob] || 0;
        el.textContent = name + " - " + count + (count === 1 ? " spawn" : " spawns") + " - map " + currentMap;
    }
    renderMapPills();
}

function selectMonster(monsterId) {
    selectedMob = monsterId;

    var mapsWithMob = mapsWithMonster(monsterId);
    clearSpawns();

    if (selectedMob > 0) {
        if (!mapsWithMob.includes(String(currentMap)) && mapsWithMob.length) {
            currentMap = mapsWithMob[0];
        }
        selectMap(currentMap);
        // Move the viewport to this monster's spawn nearest the
        // center of the map that just loaded.
        centerOnClosestSpawn(currentMap, selectedMob);
    } else {
        selectMap(currentMap);
    }
    setSelectionStatus();
}

function toTitleCase(tomod) {
    return tomod.toLowerCase().split(' ').map((s) => s.charAt(0).toUpperCase() + s.substring(1)).join(' ');

}

function loadMonsters() {
    $.get("monsters.txt", function(data) {
        monsterData.length = 0;
        monsterById = {};
        var lines = data.split("\n");

        for (var i = 0; i < lines.length - 1; i++) {
            var mData = lines[i].split(",");

            var monster = new Object();
            monster.id = mData[0];
            monster.name = toTitleCase((mData[1] || "").trim());

            monsterData.push(monster);
            monsterById[monster.id] = monster;
        }
        
        refreshMonsterCombobox();
    });
}
function buildSpawnIndex() {
    spawnCountByMonster = {};
    spawnMapsByMonster = {};
    for (var i = 0; i < spawnData.length; i++) {
        var spawn = spawnData[i];
        if (!spawn.monster) continue;
        spawnCountByMonster[spawn.monster] = (spawnCountByMonster[spawn.monster] || 0) + 1;
        var maps = spawnMapsByMonster[spawn.monster] || (spawnMapsByMonster[spawn.monster] = []);
        if (!maps.includes(spawn.map)) maps.push(spawn.map);
    }
}

function monsterLabel(id) {
    if (String(id) === "0") return "-NONE-";
    if (String(id) === "-1") return "-ALL-";
    var info = monsterById[id];
    return info ? info.name : "Monster #" + id;
}

// -NONE- / -ALL- first, then every monster (alphabetical), filtered
// by the query (name substring, or id prefix for numeric queries).
// Each monster carries its spawn count / maps as a hint so the full
// list stays discoverable while typing.
function escHtml(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
        return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
}

function monsterOptionsFor(query) {
    var q = (query || "").trim().toLowerCase();
    var options = [];
    if (!q || "-none-".includes(q)) options.push({ id: "0", label: "-NONE-", meta: "" });
    if (!q || "-all-".includes(q)) options.push({ id: "-1", label: "-ALL-", meta: "every spawn" });
    var sorted = monsterData.filter(m => String(m.id) !== "0")
                            .slice().sort((a, b) => a.name.localeCompare(b.name));
    for (var i = 0; i < sorted.length; i++) {
        var m = sorted[i];
        if (q && !m.name.toLowerCase().includes(q) && !String(m.id).startsWith(q)) continue;
        var count = spawnCountByMonster[m.id] || 0;
        var maps = (spawnMapsByMonster[m.id] || []).slice().sort();
        var meta = count ? count + (count === 1 ? " spawn" : " spawns") +
                   (maps.length ? " \u00b7 maps " + maps.join(",") : "") : "no spawns";
        options.push({ id: String(m.id), label: m.name, meta: meta });
    }
    return options;
}

var comboboxOptions = [];
var comboboxActive = -1;

function renderMonsterOptions(query, activeIndex) {
    var list = document.getElementById("monster_list");
    if (!list) return;
    comboboxOptions = monsterOptionsFor(query);
    comboboxActive = activeIndex == null ? -1 :
        Math.max(0, Math.min(activeIndex, comboboxOptions.length - 1));
    list.innerHTML = comboboxOptions.map((o, i) =>
        `<li role="option" data-id="${o.id}" class="${i === comboboxActive ? "active" : ""}${String(o.id) === String(selectedMob) ? " selected" : ""}" aria-selected="${i === comboboxActive}">` +
        `${escHtml(o.label)}<span class="meta">${escHtml(o.meta)}</span></li>`).join("") ||
        '<li class="meta">No matches</li>';
}

function refreshMonsterCombobox() {
    var list = document.getElementById("monster_list");
    if (list && !list.hidden) {
        var input = document.getElementById("monster_search");
        renderMonsterOptions(input ? input.value : "");
    }
}

function openMonsterList() {
    var list = document.getElementById("monster_list");
    var input = document.getElementById("monster_search");
    if (!list) return;
    // Opening via focus/browse shows the full list for discovery,
    // unless the input holds a typed filter that isn't just the
    // currently selected monster's label.
    var query = "";
    if (input && input.value && input.value !== monsterLabel(selectedMob)) {
        query = input.value;
    }
    renderMonsterOptions(query);
    list.hidden = false;
    if (input) input.setAttribute("aria-expanded", "true");
}

function closeMonsterList() {
    var list = document.getElementById("monster_list");
    if (list) list.hidden = true;
    var input = document.getElementById("monster_search");
    if (input) input.setAttribute("aria-expanded", "false");
    comboboxActive = -1;
}

function selectFromCombobox(id) {
    var input = document.getElementById("monster_search");
    if (input) input.value = monsterLabel(id);
    closeMonsterList();
    clearPortals();
    selectMonster(id);
    drawPortals(currentMap);
    // Not refocusing the input here: the focus handler would
    // immediately reopen the list we just closed.
}

function initMonsterCombobox() {
    var input = document.getElementById("monster_search");
    var list = document.getElementById("monster_list");
    var browse = document.getElementById("monster_browse");
    if (!input || !list) return;

    input.addEventListener("focus", openMonsterList);
    input.addEventListener("click", function () {
        if (list.hidden) openMonsterList();
    });
    input.addEventListener("input", function () {
        renderMonsterOptions(input.value);
        list.hidden = false;
        input.setAttribute("aria-expanded", "true");
    });
    input.addEventListener("keydown", function (e) {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            if (list.hidden) { openMonsterList(); return; }
            var delta = e.key === "ArrowDown" ? 1 : -1;
            var next = comboboxActive < 0 ? 0 : comboboxActive + delta;
            renderMonsterOptions(input.value, next);
        } else if (e.key === "Enter") {
            e.preventDefault();
            if (!list.hidden && comboboxActive >= 0 && comboboxOptions[comboboxActive]) {
                selectFromCombobox(comboboxOptions[comboboxActive].id);
            } else if (comboboxOptions.length === 1) {
                selectFromCombobox(comboboxOptions[0].id);
            }
        } else if (e.key === "Escape") {
            input.value = monsterLabel(selectedMob || 0);
            closeMonsterList();
            input.blur();
        }
    });
    if (browse) browse.addEventListener("click", function () {
        if (list.hidden) { openMonsterList(); input.focus(); }
        else closeMonsterList();
    });
    list.addEventListener("click", function (e) {
        var li = e.target && e.target.closest ? e.target.closest("[data-id]") : null;
        if (li) selectFromCombobox(li.dataset.id);
    });
    document.addEventListener("click", function (e) {
        var box = document.getElementById("monster_combobox");
        if (box && !box.contains(e.target)) closeMonsterList();
    });

    var pills = document.getElementById("map_pills");
    if (pills) pills.addEventListener("click", function (e) {
        var btn = e.target && e.target.closest ? e.target.closest("[data-map]") : null;
        if (btn) selectMap(btn.dataset.map);
    });
    renderMapPills();
}

function parsePortals(data, source) {
        var lines = data.split(/\r?\n/);
        // Strip headers of first line
        for (var i = 1; i < lines.length; i++){
            pData = lines[i].split(",");
            if(pData[0] == "") continue;

            var portal = new Object();

            portal.map = pData[0];
            portal.x = pData[1];
            portal.y = pData[2];
            portal.to_map = pData[3];
            portal.to_x = pData[4];
            portal.to_y = pData[5];
            portal.note = pData[6];
            portal.img = pData[7] ? pData[7].trim() : "";
            portal.source = source;
            //Calculate vx/vy for to coords
            //viewport coords
            var x = parseInt(portal.to_x) + PORTAL_TILE_OFFSET_X;
            var y = parseInt(portal.to_y);

            var sx = (x - y) * tileWidth;
            sx += mapWidth / 2 + tileWidth; // diamond centre, not sprite left edge
            var sy = (x + y) * tileHeight + tileHeight;
            var vx = sx / mapWidth; //viewport x
            var vy = sy / mapHeight; //viewport y
            
            portal.to_vx = vx;
            portal.to_vy = vy;

            portalData.push(portal);
        }
}
function loadPortals() {
    // Human-curated and map-extracted warps are kept in separate files;
    // both are loaded into portalData (tagged with .source) for drawing.
    portalData.length = 0;
    var remaining = 2;
    function oneLoaded() {
        remaining--;
        if (remaining == 0) {
            var show = document.getElementById("show_portals");
            if (show && show.checked) {
                clearPortals();
                drawPortals(currentMap);
            }
        }
    }
    $.get("human-warps.txt", function(data) {
        parsePortals(data, "human");
    }).fail(function() {
        console.error("Failed to load human-warps.txt");
    }).always(oneLoaded);
    $.get("extracted-warps.txt", function(data) {
        parsePortals(data, "extracted");
    }).fail(function() {
        console.error("Failed to load extracted-warps.txt");
    }).always(oneLoaded);
}
function loadSpawns() {
    $.get("monster-spawns.txt", function(data) {
        var lines = data.split("\n");
        var npcCount = 0;

        for (var i = 0; i < lines.length; i++) {
            var sData = lines[i].split(",");

            var spawn = new Object();

            spawn.x = sData[0];
            spawn.y = sData[1];
            spawn.z = sData[2];
            spawn.map = sData[3];
            spawn.monster = sData[4];
            if (sData[5] != ""){
                spawn.scriptName = sData[5];
            }
            if (spawn.monster == VENDOR_MONSTER_ID) {
                spawn.npcId = ++npcCount;
            }
            // Name is resolved lazily in drawSpawns(): monsters.txt
            // and the spawn table load asynchronously, so resolving
            // here races and can blank every name to "No name...".
            spawnData.push(spawn);
        }
        buildSpawnIndex();
        refreshMonsterCombobox();
    });

    //spawnData.sort((a, b) => ((a.y > b.y) ? 1 : (a.y < b.y) ? -1 : 0));
    //spawnData.sort((a, b) => ((a.x > b.x) ? -1 : (a.x < b.x) ? 1 : 0));
    spawnData.sort();
}
function drawPortals(mapNr) {
    if(document.getElementById("show_portals").checked){
        for (var i = 0; i < portalData.length; i++) {
            var portal = portalData[i];

            if(portal.map != mapNr) continue;
            var x = parseInt(portal.x) + PORTAL_TILE_OFFSET_X;
            var y = parseInt(portal.y);

            var sx = (x - y) * tileWidth;
            sx += mapWidth / 2 + tileWidth; // diamond centre, not sprite left edge
            var sy = (x + y) * tileHeight + tileHeight;
            var vx = sx / mapWidth; //viewport x
            var vy = sy / mapHeight; //viewport y

            var elem = document.createElement("div");
            elem.style.zIndex = parseInt(vy*1000);
            elem.classList.add('portal-pointer');
            var svg_img = document.createElement("img");
            svg_img.src = portal.img;
            svg_img.style.filter = 'drop-shadow(0 0 0.75rem gold)';

            var tooltip = document.createElement("span");
            tooltip.classList.add('tooltip');
            tooltip.innerText = portal.note;
            elem.appendChild(tooltip);
            elem.id = "portal" + i;

            //Give elem portal data for event handler
            elem.portal = portal;

            elem.portal.vx = vx;
            elem.portal.vy = vy;
            elem.appendChild(svg_img);
            viewer.addOverlay({
                element: elem,
                location: new OpenSeadragon.Point(vx, vy),
                placement: OpenSeadragon.Placement.CENTER
            });
            var tracker = new OpenSeadragon.MouseTracker(
                    {
                        element: document.getElementById("portal"+i),
                        clickHandler: function (e){
                            var portal = e.eventSource.element.portal;
                            
                            viewer.goToPage(portal.to_map - 1);
                            //portalToMap(portal.to_map);
                            selectMap(portal.to_map);
                            viewer.viewport.goHome(true);
                            viewer.viewport.zoomTo(5, new OpenSeadragon.Point(portal.to_vx, portal.to_vy));
                            viewer.viewport.panTo(new OpenSeadragon.Point(0.5, 0.5));
                        }
                    }
                );
            console.log("Portal for map" + mapNr + " found at x: " + vx + " , y: " + vy);
        }
    }
}

function clearPortals(){

    $(".portal-pointer").each( function (i) {
        viewer.removeOverlay(this);
    });
}

// Side panel embedding faldonpedia.html (static, same-origin iframe).
// ?embed=1 tells the Faldonpedia page to hide its own header.
var pendingPanelRoute = null;

function openFaldonpediaPanel(kind, id, panelTitle) {
    var panel = document.getElementById("faldonpedia_panel");
    var frame = document.getElementById("faldonpedia_frame");
    var openLink = document.getElementById("panel_open");
    var title = document.getElementById("panel_title");
    if (!panel || !frame) return;
    var url = "faldonpedia.html?embed=1#/" + kind + "/" + id;
    pendingPanelRoute = "#/" + kind + "/" + id;
    if (frame.getAttribute("src") !== url) {
        frame.setAttribute("src", url);
    }
    if (openLink) openLink.setAttribute("href", "faldonpedia.html#/" + kind + "/" + id);
    if (title) {
        var info = kind === "monster" ? monsterById[id] : null;
        title.textContent = panelTitle || (info ? info.name : "Faldonpedia");
    }
    panel.hidden = false;
}

// The embedded Faldonpedia posts its current route on every
// navigation (breadcrumbs, drop clicks, ...); keep the panel
// title and "Open full page" link in sync with it.
function followSpawnsEnabled() {
    var cb = document.getElementById("follow_spawns");
    return !cb || cb.checked !== false;
}

function onFaldonpediaMessage(e) {
    var frame = document.getElementById("faldonpedia_frame");
    if (!frame || e.source !== frame.contentWindow) return;
    if (!e.data || e.data.type !== "faldonpedia-route") return;
    var title = document.getElementById("panel_title");
    if (title && e.data.title) title.textContent = e.data.title;
    var openLink = document.getElementById("panel_open");
    if (openLink && e.data.hash) {
        openLink.setAttribute("href", "faldonpedia.html" + e.data.hash);
    }
    // The route the panel was opened with is not a user selection
    // inside the panel -- ignore it so clicking a spawn marker
    // doesn't make the map jump. Later navigations to a monster
    // select it on the map, as if chosen from the combobox.
    if (e.data.hash === pendingPanelRoute) {
        pendingPanelRoute = null;
        return;
    }
    var panel = document.getElementById("faldonpedia_panel");
    if (e.data.kind === "monster" && e.data.id != null && panel && !panel.hidden &&
            followSpawnsEnabled() &&
            parseInt(selectedMob, 10) !== e.data.id) {
        var input = document.getElementById("monster_search");
        if (input) input.value = monsterLabel(e.data.id);
        clearPortals();
        selectMonster(String(e.data.id));
        drawPortals(currentMap);
    }
}

function closeFaldonpediaPanel() {
    var panel = document.getElementById("faldonpedia_panel");
    if (panel) panel.hidden = true;
}

function drawSpawns(mapNr, monsterId) {

    for (var i = 0; i < spawnData.length; i++) {
        var spawn = spawnData[i];
        if(monsterId != ALL_SPAWNS){
            if (spawn.map != mapNr || spawn.monster != monsterId) {
                continue;
            }
        }

        if(spawn.map != mapNr) continue;

        var x = parseInt(spawn.x);
        var y = parseInt(spawn.y);

        var sx = (x - y) * tileWidth;
        sx += mapWidth / 2 + tileWidth; // diamond centre, not sprite left edge
        var sy = (x + y) * tileHeight + tileHeight;
        var vx = sx / mapWidth; //viewport x
        var vy = sy / mapHeight; //viewport y

        var elem = document.createElement("div");
        elem.classList.add('spawn-pointer');
        var svg_img = document.createElement("img");
        svg_img.src = "images/Down_arrow_red.png";
        svg_img.style.filter = 'hue-rotate('+spawn.monster*20+'deg)';

        var tooltip = document.createElement("span");
        tooltip.classList.add('tooltip');
        if(spawn.scriptName){
            tooltip.innerText = spawn.scriptName;
        }else{
            var monsterInfo = monsterById[spawn.monster] || monsterData[spawn.monster];
            spawn.name = monsterInfo ? monsterInfo.name : "No name for ID " + spawn.monster;
            tooltip.innerText = spawn.name;
        }
        var image = document.createElement("img");
        
        image.classList.add('mob-image');
        image.src = "images/mob-art/"+spawn.monster+".png"
        
        image.onerror = function (){this.style.display='none'}
       
        //Fix for other spawn markers overlapping tool tips
        elem.style.zIndex = parseInt(vy*1000);
        tooltip.appendChild(image);
        elem.appendChild(tooltip);
        elem.id = "spawn" + i;
        elem.appendChild(svg_img);
        viewer.addOverlay(elem,
            new OpenSeadragon.Point(vx, vy),
            OpenSeadragon.Placement.CENTER
        );
        elem.spawn = spawn;
        new OpenSeadragon.MouseTracker({
            element: elem,
            clickHandler: function (e) {
                var sp = e.eventSource.element.spawn;
                // A named vendor is an NPC, not just a -vendor-
                // monster spawn: open its NPC page. Unnamed spawns
                // (and every other monster) keep the monster page.
                if (sp.scriptName && sp.npcId) {
                    openFaldonpediaPanel("npc", sp.npcId, sp.scriptName);
                } else {
                    openFaldonpediaPanel("monster", sp.monster);
                }
            }
        });
        console.log("Spawn for " + monsterId + " found at x: " + vx + " , y: " + vy);
    }
}

function clearSpawns() {
    $(".spawn-pointer").each( function (i) {
        viewer.removeOverlay(this);
    });
}


function startViewport() {

    osConfig = {
        id: "faldon-map",
        backgroundColor: "transparent",
        showNavigator: true,
        navigatorPosition: "BOTTOM_LEFT",
        prefixUrl: "images/",
        toolbarDiv: "toolbar-div",
        preserveViewport: true,
        tileSources: [
            'static/maps/huge/1.dzi', 
            'static/maps/huge/2.dzi',
            'static/maps/huge/3.dzi',
            'static/maps/huge/4.dzi',
            'static/maps/huge/5.dzi',
            'static/maps/huge/6.dzi',
            'static/maps/huge/7.dzi', 
            'static/maps/huge/8.dzi',
            'static/maps/huge/9.dzi',
        ]
    }

    viewer = OpenSeadragon(osConfig);

    var config = {
        widgets: [
            'COMMENT', {
                widget: 'TAG',
                vocabulary: ["monster",
                    "npc",
                    "religion",
                    "easy",
                    "medium",
                    "hard",
                    "portal"
                ]
            }
        ]
    };
    anno = OpenSeadragon.Annotorious(viewer, config);
    map = document.getElementById('faldon-map');
}


function portalToMap(mapNum){
    selectMap(mapNum);
    drawSpawns(mapNum, selectedMob);
    drawPortals(mapNum);
}
function selectMap(mapNum) {
    currentMap = mapNum;
    renderMapPills();
    viewer.goToPage(mapNum - 1);
    drawSpawns(currentMap, selectedMob);
    drawPortals(currentMap);
}

function startApp() {
    loadPortals();
    loadMonsters();
    loadSpawns();
    startViewport();
    selectMonster(0);
    selectMap(DEFAULT_MAP);


    window.addEventListener("message", onFaldonpediaMessage);
    var followCb = document.getElementById("follow_spawns");
    if (followCb) {
        try {
            var storedFollow = localStorage.getItem("faldonpedia_follow_spawns");
            if (storedFollow !== null) followCb.checked = storedFollow === "1";
        } catch (e) {}
        followCb.addEventListener("change", function () {
            try { localStorage.setItem("faldonpedia_follow_spawns", followCb.checked ? "1" : "0"); } catch (e) {}
        });
    }
    var panelClose = document.getElementById("panel_close");
    if (panelClose) panelClose.addEventListener("click", closeFaldonpediaPanel);
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") closeFaldonpediaPanel();
    });

    initMonsterCombobox();

    $("#show_portals").change(function(evt) {
        if(this.checked){
            drawPortals(currentMap);
        }else{
            clearPortals();
        }
    });

}

window.onload = function() {
    console.log("Starting...");
    startApp();
    document.getElementById("show_portals").checked = false;
}
