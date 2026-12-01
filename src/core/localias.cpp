// TW3SE core - one string id read in place of another: text, voice and lip sync of a line together. The game keeps
// a line's text, its recording and its mouth animation in one "language pack" per string id; three functions of
// the localization manager take the id (read in 5.02, 30.11.): the pack now (GetLanguagePack(manager, id, ...) -
// GetLocalizedText and a story-scene line use it), the pack loaded in the background (RequestLanguagePack(manager,
// id) - a scene line with a voice), and its release (ReleaseLanguagePack(manager, id)). Hooked on the first alias,
// each turns an aliased id into its target before the game looks it up - a DLC's own lines stand in for the game's,
// and the scenes keep their ids. Used for the female witcher: Geralt's ids read her lines while she is played.
#include "core.h"
#include <atomic>
#include <mutex>
#include <shared_mutex>
#include <string>
#include <unordered_map>

namespace tw3se {
namespace {
struct Alias {
    uint32_t to;
    std::string owner;  // the Lua mod that set it
};
std::shared_mutex g_mx;
std::unordered_map<uint32_t, Alias> g_alias;
std::atomic<int> g_count{0};

uint32_t Target(uint32_t id) {
    if (!g_count.load(std::memory_order_relaxed)) return id;
    std::shared_lock<std::shared_mutex> l(g_mx);
    auto it = g_alias.find(id);
    return it == g_alias.end() ? id : it->second.to;
}

using GetPack_t = void* (*)(void* manager, uint32_t id, char flag, void* lang, uint32_t extra);
using RequestPack_t = void* (*)(void* manager, uint32_t id);
using ReleasePack_t = void (*)(void* manager, uint32_t id);
GetPack_t oGetPack = nullptr;
RequestPack_t oRequestPack = nullptr;
ReleasePack_t oReleasePack = nullptr;

void* GetPackHook(void* manager, uint32_t id, char flag, void* lang, uint32_t extra) {
    return oGetPack(manager, Target(id), flag, lang, extra);
}
void* RequestPackHook(void* manager, uint32_t id) { return oRequestPack(manager, Target(id)); }
// the pack is kept under the id it was loaded by - the release has to name the same one
void ReleasePackHook(void* manager, uint32_t id) { oReleasePack(manager, Target(id)); }

bool EnsureHooks() {
    static int state = 0;  // 0 not tried, 1 in, -1 failed
    if (state) return state > 0;
    void* get = reinterpret_cast<void*>(Address("CLocalizationManager::GetLanguagePack"));
    void* req = reinterpret_cast<void*>(Address("CLocalizationManager::RequestLanguagePack"));
    void* rel = reinterpret_cast<void*>(Address("CLocalizationManager::ReleaseLanguagePack"));
    // all three or none: a pack requested by one id and released by another would never be freed
    bool ok = get && req && rel && Hook(get, reinterpret_cast<void*>(&GetPackHook), reinterpret_cast<void**>(&oGetPack)) &&
              Hook(req, reinterpret_cast<void*>(&RequestPackHook), reinterpret_cast<void**>(&oRequestPack)) &&
              Hook(rel, reinterpret_cast<void*>(&ReleasePackHook), reinterpret_cast<void**>(&oReleasePack));
    Log("localias: language pack hooks %s", ok ? "in" : "NOT in (an address is missing)");
    state = ok ? 1 : -1;
    return ok;
}
}  // namespace

bool LocAliasSet(uint32_t id, uint32_t to, const std::string& owner) {
    if (!id || !to || !EnsureHooks()) return false;
    std::unique_lock<std::shared_mutex> l(g_mx);
    g_alias[id] = {to, owner};
    g_count.store(static_cast<int>(g_alias.size()));
    return true;
}

bool LocAliasClear(uint32_t id) {
    std::unique_lock<std::shared_mutex> l(g_mx);
    bool had = g_alias.erase(id) != 0;
    g_count.store(static_cast<int>(g_alias.size()));
    return had;
}

int LocAliasDropOwner(const std::string& owner) {
    std::unique_lock<std::shared_mutex> l(g_mx);
    int n = 0;
    for (auto it = g_alias.begin(); it != g_alias.end();) {
        if (it->second.owner == owner) {
            it = g_alias.erase(it);
            ++n;
        } else {
            ++it;
        }
    }
    g_count.store(static_cast<int>(g_alias.size()));
    return n;
}

int LocAliasCount() { return g_count.load(); }

}  // namespace tw3se
