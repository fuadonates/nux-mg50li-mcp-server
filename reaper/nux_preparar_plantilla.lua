-- NUX MG-50Li: deja lista la plantilla de grabación de REAPER (se corre una sola vez).
--
-- Uso:
--   1. Abre reaper/plantilla_grabacion_mg50li.RPP en REAPER (ASIO NUX, 48 kHz, 128).
--   2. Acciones > Show action list > New action > Load ReaScript, elige este archivo y
--      ejecútalo.
--
-- Qué hace:
--   - Revisa las pistas de la plantilla y sus entradas (IN 1/2 procesada, IN 3 DI,
--     IN 1/2 REAMP, MIDI para la batería).
--   - Inserta MT Power Drum Kit 2 en BATERIA y Valhalla Supermassive al 100 % wet en
--     REVERB BUS (solo si aún no están).
--   - Apunta la salida MIDI de la pista "NUX MIDI" a la pedalera (para
--     nux_marcadores_a_midi.lua), si REAPER ve su puerto MIDI.
--   - Guarda todo como plantilla de proyecto "MG-50Li grabacion.RPP" en la carpeta
--     ProjectTemplates de REAPER (File > Project templates la muestra).
-- No toca la pedalera: no envía MIDI, solo configura el proyecto.

local TEMPLATE_NAME = "MG-50Li grabacion.RPP"

-- Nombres posibles de cada plugin según cómo lo haya escaneado REAPER.
local FX = {
  ["BATERIA"] = {
    "VST3i: MT-PowerDrumKit", "VSTi: MT-PowerDrumKit", "MT-PowerDrumKit",
    "MT Power Drum Kit 2", "MT-PowerDrumKit2",
  },
  ["REVERB BUS"] = {
    "VST3: ValhallaSupermassive", "VST: ValhallaSupermassive", "ValhallaSupermassive",
    "Valhalla Supermassive",
  },
}

-- Entrada de grabación esperada (I_RECINPUT): 1024 = estéreo desde IN 1,
-- 2 = mono IN 3, 6112 = MIDI de todos los dispositivos y canales.
local INPUTS = {
  ["GTR PROCESADA"] = 1024,
  ["GTR DI"] = 2,
  ["REAMP"] = 1024,
  ["BATERIA"] = 6112,
}

local report = {}
local function say(line) report[#report + 1] = line end

local function find_track(prefix)
  for i = 0, reaper.CountTracks(0) - 1 do
    local track = reaper.GetTrack(0, i)
    local _, name = reaper.GetTrackName(track)
    if name:sub(1, #prefix) == prefix then return track, name end
  end
  return nil
end

local function has_fx(track, names)
  for i = 0, reaper.TrackFX_GetCount(track) - 1 do
    local _, fx = reaper.TrackFX_GetFXName(track, i, "")
    for _, n in ipairs(names) do
      local short = n:gsub("^VST3?i?: ", "")
      if fx:lower():find(short:lower(), 1, true) then return i end
    end
  end
  return nil
end

local function add_fx(prefix, names)
  local track = find_track(prefix)
  if not track then say("Falta la pista " .. prefix .. ".") return nil, nil end
  local found = has_fx(track, names)
  if found then say(prefix .. ": el plugin ya estaba.") return track, found end
  for _, n in ipairs(names) do
    local index = reaper.TrackFX_AddByName(track, n, false, -1)
    if index >= 0 then
      say(prefix .. ": insertado " .. n .. ".")
      return track, index
    end
  end
  say(prefix .. ": no encontré el plugin. Revisa que REAPER lo haya escaneado "
      .. "(Options > Preferences > Plug-ins > VST > Re-scan).")
  return track, nil
end

local function set_wet_full(track, index)
  for p = 0, reaper.TrackFX_GetNumParams(track, index) - 1 do
    local _, pname = reaper.TrackFX_GetParamName(track, index, p, "")
    if pname:lower() == "mix" then
      reaper.TrackFX_SetParamNormalized(track, index, p, 1.0)
      say("REVERB BUS: Mix al 100 % wet.")
      return
    end
  end
  say("REVERB BUS: no encontré el parámetro Mix; súbelo a 100 % a mano.")
end

local function check_inputs()
  for prefix, want in pairs(INPUTS) do
    local track = find_track(prefix)
    if not track then
      say("Falta la pista " .. prefix .. ".")
    elseif reaper.GetMediaTrackInfo_Value(track, "I_RECINPUT") ~= want then
      reaper.SetMediaTrackInfo_Value(track, "I_RECINPUT", want)
      say(prefix .. ": entrada corregida.")
    end
  end
end

local function point_midi_out()
  local track = find_track("NUX MIDI")
  if not track then say("Falta la pista NUX MIDI.") return end
  for i = 0, math.min(reaper.GetMaxMidiOutputs(), 32) - 1 do -- I_MIDIHWOUT: 5 bits
    local ok, name = reaper.GetMIDIOutputName(i, "")
    local low = (name or ""):lower()
    if ok and (low:find("nux", 1, true) or low:find("mg%-50") or low:find("mg50")) then
      reaper.SetMediaTrackInfo_Value(track, "I_MIDIHWOUT", i * 32) -- todos los canales
      say("NUX MIDI: salida MIDI a " .. name .. ".")
      return
    end
  end
  say("NUX MIDI: REAPER no ve el puerto MIDI de la pedalera. Actívalo en Preferences > "
      .. "MIDI Devices (salida) y vuelve a correr este script. Cierra NUX Audio antes.")
end

reaper.Undo_BeginBlock()
check_inputs()
local _ = add_fx("BATERIA", FX["BATERIA"])
local rv_track, rv_index = add_fx("REVERB BUS", FX["REVERB BUS"])
if rv_track and rv_index then set_wet_full(rv_track, rv_index) end
point_midi_out()
reaper.Undo_EndBlock("Preparar plantilla MG-50Li", -1)

local sep = package.config:sub(1, 1)
local folder = reaper.GetResourcePath() .. sep .. "ProjectTemplates"
reaper.RecursiveCreateDirectory(folder, 0)
local path = folder .. sep .. TEMPLATE_NAME
if reaper.Main_SaveProjectEx then
  reaper.Main_SaveProjectEx(0, path, 0)
  say("Plantilla guardada en " .. path .. ".")
  say("Ojo: el proyecto abierto ahora ES la plantilla. Ciérralo y empieza cada canción "
      .. "con File > Project templates > MG-50Li grabacion, así no grabas dentro de ella.")
else
  say("Guárdala a mano: File > Project templates > Save project as template, "
      .. "con el nombre " .. TEMPLATE_NAME .. ".")
end
say("Para abrirla siempre: Preferences > Project > Default project template.")

reaper.ShowMessageBox(table.concat(report, "\n"), "Plantilla MG-50Li", 0)
