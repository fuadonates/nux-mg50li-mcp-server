-- Minimal stand-in for REAPER's ReaScript API, enough to run
-- reaper/nux_preparar_plantilla.lua outside REAPER. Before loading it the test sets
-- TRACKS (list of {name, input, fx = {names}}), INSTALLED (plugin names REAPER can add),
-- MIDI_OUTS (list of {name, ok}) and SAVE_API (false hides Main_SaveProjectEx).
-- report() returns one line per fact: "FX <track> <fx>", "INPUT <track> <n>",
-- "MIDIOUT <track> <n>", "PARAM <track> <fx> <param> <value>", "SAVED <path>", "MSG <text>".

local tracks = {}
for i, t in ipairs(TRACKS or {}) do
  tracks[i] = { name = t.name, input = t.input or 0, midiout = -1, fx = {} }
  for _, f in ipairs(t.fx or {}) do
    table.insert(tracks[i].fx, { name = f, params = { "Mix", "Delay" }, values = {} })
  end
end
local saved, message = nil, nil

reaper = {}
function reaper.CountTracks() return #tracks end
function reaper.GetTrack(_, i) return tracks[i + 1] end
function reaper.GetTrackName(track) return true, track.name end
function reaper.TrackFX_GetCount(track) return #track.fx end
function reaper.TrackFX_GetFXName(track, i) return true, track.fx[i + 1].name end
function reaper.TrackFX_AddByName(track, name, rec, mode)
  assert(rec == false and mode == -1, "must add a new instance on the track")
  for _, n in ipairs(INSTALLED or {}) do
    if n == name then
      table.insert(track.fx, { name = name, params = { "Delay", "Mix" }, values = {} })
      return #track.fx - 1
    end
  end
  return -1
end
function reaper.TrackFX_GetNumParams(track, i) return #track.fx[i + 1].params end
function reaper.TrackFX_GetParamName(track, i, p) return true, track.fx[i + 1].params[p + 1] end
function reaper.TrackFX_SetParamNormalized(track, i, p, v)
  track.fx[i + 1].values[track.fx[i + 1].params[p + 1]] = v
  return true
end
function reaper.GetMediaTrackInfo_Value(track, key)
  if key == "I_RECINPUT" then return track.input end
  if key == "I_MIDIHWOUT" then return track.midiout end
  error("unexpected key " .. key)
end
function reaper.SetMediaTrackInfo_Value(track, key, value)
  if key == "I_RECINPUT" then track.input = value
  elseif key == "I_MIDIHWOUT" then track.midiout = value
  else error("unexpected key " .. key) end
  return true
end
function reaper.GetMaxMidiOutputs() return #(MIDI_OUTS or {}) end
function reaper.GetMIDIOutputName(i)
  local m = MIDI_OUTS[i + 1]
  return m.ok, m.name
end
function reaper.Undo_BeginBlock() end
function reaper.Undo_EndBlock() end
function reaper.GetResourcePath() return "C:\\REAPER" end
function reaper.RecursiveCreateDirectory() return 1 end
if SAVE_API ~= false then
  function reaper.Main_SaveProjectEx(proj, path, options)
    assert(proj == 0 and options == 0)
    saved = path
  end
end
function reaper.ShowMessageBox(text) message = text end

function report()
  local out = {}
  for _, t in ipairs(tracks) do
    out[#out + 1] = string.format("INPUT %s %d", t.name, t.input)
    if t.midiout >= 0 then out[#out + 1] = string.format("MIDIOUT %s %d", t.name, t.midiout) end
    for _, f in ipairs(t.fx) do
      out[#out + 1] = string.format("FX %s %s", t.name, f.name)
      for k, v in pairs(f.values) do
        out[#out + 1] = string.format("PARAM %s %s %s %.2f", t.name, f.name, k, v)
      end
    end
  end
  if saved then out[#out + 1] = "SAVED " .. saved end
  if message then out[#out + 1] = "MSG " .. message end
  return table.concat(out, "\n")
end
