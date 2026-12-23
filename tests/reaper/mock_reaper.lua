-- Minimal stand-in for REAPER's ReaScript API, enough to run
-- reaper/nux_marcadores_a_midi.lua outside REAPER. The test sets MARKERS (list of
-- {pos, name, region}), TRACKS (list of names) and OLD_ITEMS (MIDI items already on
-- the "NUX MIDI" track) before loading this file, then runs the script.
-- Output, one line each: "CC <ms> <cc> <value> <channel>", "MSG <text>", "DELETED <n>".

table.sort(MARKERS or {}, function(a, b) return a.pos < b.pos end) -- REAPER enumerates by position
local tracks = {}
for i, name in ipairs(TRACKS or {}) do
  tracks[i] = { name = name, items = {} }
end
for _ = 1, (OLD_ITEMS or 0) do
  if tracks[1] then table.insert(tracks[1].items, { take = { midi = true, ccs = {} } }) end
end
local deleted = 0
local created = {}

reaper = {}
function reaper.CountTracks() return #tracks end
function reaper.GetTrack(_, i) return tracks[i + 1] end
function reaper.GetTrackName(track) return true, track.name end
function reaper.ShowMessageBox(text) print("MSG " .. text) end
function reaper.CountProjectMarkers()
  local markers, regions = 0, 0
  for _, m in ipairs(MARKERS or {}) do
    if m.region then regions = regions + 1 else markers = markers + 1 end
  end
  return markers + regions, markers, regions
end
function reaper.EnumProjectMarkers3(_, i)
  local m = MARKERS[i + 1]
  if not m then return 0 end
  return i + 1, m.region or false, m.pos, m.region and m.pos + 1 or 0, m.name, i + 1, 0
end
function reaper.Undo_BeginBlock() end
function reaper.Undo_EndBlock() end
function reaper.UpdateArrange() end
function reaper.CountTrackMediaItems(track) return #track.items end
function reaper.GetTrackMediaItem(track, i) return track.items[i + 1] end
function reaper.GetActiveTake(item) return item.take end
function reaper.TakeIsMIDI(take) return take.midi end
function reaper.DeleteTrackMediaItem(track, item)
  for i, it in ipairs(track.items) do
    if it == item then table.remove(track.items, i); deleted = deleted + 1; break end
  end
  return true
end
function reaper.CreateNewMIDIItemInProj(track, start, finish)
  assert(start == 0 and finish > start, "item must start at 0")
  local item = { take = { midi = true, ccs = {}, finish = finish } }
  table.insert(track.items, item)
  created[#created + 1] = item
  return item
end
function reaper.MIDI_GetPPQPosFromProjTime(take, time)
  assert(time <= take.finish, "event after the end of the item")
  return time * 1000 -- 1 ppq per ms keeps the output readable
end
function reaper.MIDI_InsertCC(take, selected, muted, ppq, status, chan, cc, value)
  assert(status == 0xB0, "only Control Change")
  table.insert(take.ccs, { ppq = ppq, chan = chan, cc = cc, value = value })
  return true
end
function reaper.MIDI_Sort(take)
  table.sort(take.ccs, function(a, b) return a.ppq < b.ppq end)
end
function reaper.GetSetMediaItemTakeInfo_String() return true, "" end

function report()
  if deleted > 0 then print("DELETED " .. deleted) end
  for _, item in ipairs(created) do
    for _, e in ipairs(item.take.ccs) do
      print(string.format("CC %d %d %d %d", math.floor(e.ppq + 0.5), e.cc, e.value, e.chan))
    end
  end
end
