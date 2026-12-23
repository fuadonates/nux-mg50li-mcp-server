-- NUX MG-50Li: marcadores de REAPER -> cambios de preset y escena por MIDI.
--
-- Uso:
--   1. Crea una pista llamada "NUX MIDI". En su botón de ruteo, salida MIDI por
--      hardware = "NUX MG-50 MIDI OUT" (todos los canales). Cierra NUX Audio.
--      Una sola vez en REAPER (Ctrl+P):
--        - Audio > MIDI Outputs: doble clic en "NUX MG-50 MIDI OUT", marca
--          "Enable output to this device" y "Do not send reset messages".
--        - Audio > Playback: en "Reset MIDI CC/Pitch on" desmarca playback start,
--          playback stop y playback loop/skip. Si no, REAPER manda CC84/CC85 en 0 al
--          dar play o parar y la pedalera salta a 01A (probado en REAPER 7.86).
--   2. Pon marcadores donde quieras cambiar. Nombre del marcador:
--        "90A"      cambia al preset 90A (escena según la pedalera)
--        "90A S2"   cambia a 90A y luego a la escena 2
--        "S3"       solo cambia a la escena 3 del preset que suena
--      Cualquier otro nombre se ignora.
--   3. Acciones > Show action list > New action > Load ReaScript, elige este archivo y
--      ejecútalo. Borra los ítems MIDI anteriores de la pista "NUX MIDI" y crea uno
--      nuevo con los mensajes. Vuelve a ejecutarlo cada vez que muevas marcadores.
--
-- Mensajes (canal 16, verificados en la pedalera el 2026-12-12):
--   CC84 = número de preset - 1 (01..99 -> 0..98), CC85 = letra (A 0, B 1, C 2),
--   CC93 = escena - 1. No guardan nada en la pedalera.

local TRACK_NAME = "NUX MIDI"
local CHANNEL = 15 -- canal 16, contando desde 0
local SCENE_DELAY = 0.15 -- segundos entre el cambio de preset y el de escena

local function find_track()
  for i = 0, reaper.CountTracks(0) - 1 do
    local track = reaper.GetTrack(0, i)
    local _, name = reaper.GetTrackName(track)
    if name == TRACK_NAME then return track end
  end
  return nil
end

local function parse(name)
  local upper = string.upper(name or "")
  local bank, letter = upper:match("^%s*(%d%d)([ABC])")
  -- only "S3" alone or after the preset ("90A S2"), so names like "RIFFS2" are ignored
  local scene = upper:match("^%s*S([123])%s*$") or upper:match("^%s*%d%d[ABC]%s+S([123])%s*$")
  local preset = nil
  if bank then
    local number = tonumber(bank)
    if number < 1 or number > 99 then return nil end
    preset = { cc84 = number - 1, cc85 = ({ A = 0, B = 1, C = 2 })[letter] }
  end
  if not preset and not scene then return nil end
  return preset, scene and tonumber(scene) or nil
end

local function main()
  local track = find_track()
  if not track then
    reaper.ShowMessageBox('No hay una pista llamada "' .. TRACK_NAME .. '".', "NUX", 0)
    return
  end
  local events = {}
  local _, markers, regions = reaper.CountProjectMarkers(0)
  for i = 0, markers + regions - 1 do
    local _, is_region, pos, _, name = reaper.EnumProjectMarkers3(0, i)
    if not is_region then
      local preset, scene = parse(name)
      if preset or scene then
        events[#events + 1] = { pos = pos, preset = preset, scene = scene, name = name }
      end
    end
  end
  if #events == 0 then
    reaper.ShowMessageBox('Ningún marcador tiene un nombre como "90A", "90A S2" o "S3".', "NUX", 0)
    return
  end
  reaper.Undo_BeginBlock()
  for i = reaper.CountTrackMediaItems(track) - 1, 0, -1 do
    local item = reaper.GetTrackMediaItem(track, i)
    local take = reaper.GetActiveTake(item)
    if take and reaper.TakeIsMIDI(take) then reaper.DeleteTrackMediaItem(track, item) end
  end
  local last = events[#events].pos + 2
  local item = reaper.CreateNewMIDIItemInProj(track, 0, last, false)
  local take = reaper.GetActiveTake(item)
  local function cc(time, number, value)
    local ppq = reaper.MIDI_GetPPQPosFromProjTime(take, time)
    reaper.MIDI_InsertCC(take, false, false, ppq, 0xB0, CHANNEL, number, value)
  end
  for _, e in ipairs(events) do
    local t = e.pos
    if e.preset then
      cc(t, 84, e.preset.cc84)
      cc(t + 0.01, 85, e.preset.cc85)
      t = t + SCENE_DELAY
    end
    if e.scene then cc(t, 93, e.scene - 1) end
  end
  reaper.MIDI_Sort(take)
  reaper.GetSetMediaItemTakeInfo_String(take, "P_NAME", "NUX cambios", true)
  reaper.Undo_EndBlock("NUX: marcadores a MIDI", -1)
  reaper.UpdateArrange()
  reaper.ShowMessageBox(#events .. " cambios escritos en la pista " .. TRACK_NAME .. ".", "NUX", 0)
end

main()
