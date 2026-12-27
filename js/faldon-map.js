var spawnData = new Array();
var monsterData = new Array();
var monsterById = {};
var portalData = new Array();

var mapWidth = 16384;
var mapHeight = 8192;
var app;
// Tile aspect ratio = 1:4
// tile height = (mapheight/512)/2
// tileWidth = (mapWidth/512)/2
var tileHeight = 4;
var tileWidth = 16;

var osConfig, anno, viewer, db = {};
var selectedMob;
var currentMap = "7";
var ALL_SPAWNS = -1;

// Iso-project a tile to viewport coords (same math as drawSpawns),
// plus the pixel coords used for distance-to-center comparisons.
function tileToViewport(x, y) {
    var sx = (x - y) * tileWidth + mapWidth / 2;
    var sy = (x + y) * tileHeight;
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
function selectMonster(monsterId) {
    selectedMob = monsterId;

    var mapsWithMob = new Array();

    for (var i = 0; i < spawnData.length; i++) {
        var spawn = spawnData[i];
        if (spawn.monster == monsterId) {
            var inlist = false;
            for (var m = 0; m < mapsWithMob.length; m++) {
                if (mapsWithMob[m] == spawn.map) {
                    inlist = true;
                    break;
                }
            }

            if (!inlist) {
                mapsWithMob.push(spawn.map);
            }
        }
    }
    clearSpawns();
    drawSpawns(currentMap, selectedMob);
    var sel = document.monster_form.map_select;
    sel.options.length = 0;

    if (selectedMob > 0) {
        
        for (var i = 1; i <= 9; i++) {
            var currentOption = sel.options.length;
            console.log(mapsWithMob);
            console.log(mapsWithMob.includes(""+i));
            var foundFirst = true; //ugly af hack
            if(mapsWithMob.includes(""+i)){
                sel.options[currentOption] = new Option("*Map " + i+"*", i, false, false);
                if(foundFirst && !mapsWithMob.includes(currentMap)){
                    //$("#map_select").val(currentOption+1).change();
                    selectMap(currentMap);
                }
                foundFirst = false;
            }else{
                sel.options[currentOption] = new Option("Map " + i, i, false, false);
            }
        }
        if (!mapsWithMob.includes(currentMap)) {
            currentMap = mapsWithMob[0];
            selectMap(currentMap);
        }else{
           selectMap(currentMap);
        }
        // Move the viewport to this monster's spawn nearest the
        // center of the map that just loaded.
        centerOnClosestSpawn(currentMap, selectedMob);
    } else {

        for (var i = 1; i <= 9; i++) {
            var currentOption = sel.options.length;
            sel.options[currentOption] = new Option("Map " + i, i, false, false);
        }
        selectMap(currentMap);
    }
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
        
        //Sort and draw the monster selection separately
        var sel = document.monster_form.monster_select;
        sel.options.length = 0;
        sel.options[0] = new Option("-NONE-", 0);
        sel.options[1] = new Option("-ALL-", -1);
        monsterDisplay = [...monsterData]
        monsterDisplay.shift() //Remove -NONE- at beginning
        monsterDisplay.sort((a, b) => ((a.name > b.name) ? 1 : (a.name < b.name) ? -1 : 0));
        for (var i = 0; i < monsterDisplay.length; i++) {
            var monster = monsterDisplay[i];

            sel.options[sel.options.length] = new Option(monster.name, monster.id, false, false);
        }
    });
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
            var x = parseInt(portal.to_x);
            var y = parseInt(portal.to_y);

            var sx = (x - y) * tileWidth;
            sx += mapWidth / 2;
            var sy = (x + y) * tileHeight;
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
    $.get("monster-spawns-new.txt", function(data) {
        var lines = data.split("\n");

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
            // Name is resolved lazily in drawSpawns(): monsters.txt
            // and the spawn table load asynchronously, so resolving
            // here races and can blank every name to "No name...".
            spawnData.push(spawn);
        }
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
            var x = parseInt(portal.x);
            var y = parseInt(portal.y);

            var sx = (x - y) * tileWidth;
            sx += mapWidth / 2;
            var sy = (x + y) * tileHeight;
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
        sx += mapWidth / 2;
        var sy = (x + y) * tileHeight;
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
        showNavigator: true,
        navigatorPosition: "BOTTOM_LEFT",
        prefixUrl: "images/",
        toolbarDiv: "toolbar-div",
        preserveViewport: true,
        tileSources: [
            'map/huge/1.dzi', 
            'map/huge/2.dzi',
            'map/huge/3.dzi',
            'map/huge/4.dzi',
            'map/huge/5.dzi',
            'map/huge/6.dzi',
            'map/huge/7.dzi', 
            'map/huge/8.dzi',
            'map/huge/9.dzi',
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
    //viewer.gotoPage is done in event handler
    $("#map_select").val(mapNum).change();
    drawSpawns(mapNum, selectedMob);
    drawPortals(mapNum);
}
function selectMap(mapNum) {
    currentMap = mapNum;
    $("#map_select").val(mapNum);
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
    selectMap(currentMap);


    $("#monster_select").change(function(evt) {
        selectMonster(this.value);
        clearPortals();
        drawPortals($("#map_select").val());
    });

    $("#map_select").change(function(evt) {
        selectMap(this.value);
    });

    $("#show_portals").change(function(evt) {
        if(this.checked){
            drawPortals($("#map_select").val());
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
