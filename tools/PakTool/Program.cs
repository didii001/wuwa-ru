using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;

if (args.Length < 2)
{
    Console.WriteLine("Usage: PakTool <list|extract> <paksDir> [keysJson] [filter] [outDir]");
    return 1;
}

var mode = args[0].ToLowerInvariant();
var paksDir = args[1];
var keysPath = args.Length > 2 ? args[2] : @"c:\rusif\work\keys.json";
var filter = args.Length > 3 ? args[3] : "configdb";
var outDir = args.Length > 4 ? args[4] : @"c:\rusif\work\extracted_en";

Console.WriteLine($"Loading {paksDir} ...");
var versions = new VersionContainer(EGame.GAME_WutheringWaves);
var provider = new DefaultFileProvider(paksDir, SearchOption.AllDirectories, versions, StringComparer.OrdinalIgnoreCase);
provider.Initialize();

var keysDoc = JsonDocument.Parse(File.ReadAllText(keysPath));
var mainKeyStr = keysDoc.RootElement.GetProperty("mainKey").GetString();
var keysToSubmit = new Dictionary<FGuid, FAesKey>();
if (!string.IsNullOrEmpty(mainKeyStr))
{
    keysToSubmit[new FGuid()] = new FAesKey(mainKeyStr);
}
if (keysDoc.RootElement.TryGetProperty("dynamicKeys", out var dyn))
{
    foreach (var el in dyn.EnumerateArray())
    {
        var guidStr = el.GetProperty("guid").GetString();
        var keyStr = el.GetProperty("key").GetString();
        if (!string.IsNullOrEmpty(guidStr) && !string.IsNullOrEmpty(keyStr))
        {
            keysToSubmit[new FGuid(guidStr)] = new FAesKey(keyStr);
        }
    }
}

Console.WriteLine($"Submitting {keysToSubmit.Count} AES keys...");
int mounted = provider.SubmitKeys(keysToSubmit);
Console.WriteLine($"Mounted archives: {mounted}, Unloaded: {provider.UnloadedVfs.Count}, Loaded: {provider.MountedVfs.Count}");
foreach (var u in provider.UnloadedVfs)
{
    Console.WriteLine($"  [UNLOADED] {u.Name} (guid={u.EncryptionKeyGuid})");
}
Console.WriteLine($"Total files indexed: {provider.Files.Count:N0}");

var matches = provider.Files
    .Where(kv => kv.Key.Contains(filter, StringComparison.OrdinalIgnoreCase))
    .OrderBy(kv => kv.Key, StringComparer.OrdinalIgnoreCase)
    .ToList();

Console.WriteLine($"Matches for '{filter}': {matches.Count}");
if (mode == "list")
{
    foreach (var kv in matches.Take(200))
    {
        Console.WriteLine($"  {kv.Value.Size,12:N0} | {kv.Key}");
    }
    if (matches.Count > 200) Console.WriteLine($"  ... and {matches.Count - 200} more");
}
else if (mode == "extract")
{
    Directory.CreateDirectory(outDir);
    int ok = 0, fail = 0;
    foreach (var kv in matches)
    {
        try
        {
            var data = provider.SaveAsset(kv.Key);
            var dest = Path.Combine(outDir, kv.Key.Replace('/', Path.DirectorySeparatorChar));
            Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
            File.WriteAllBytes(dest, data);
            Console.WriteLine($"  [OK] {data.Length,12:N0} | {kv.Key}");
            ok++;
        }
        catch (Exception ex)
        {
            Console.WriteLine($"  [ERR] {kv.Key}: {ex.Message}");
            fail++;
        }
    }
    Console.WriteLine($"Done! Extracted={ok}, Failed={fail}");
}

return 0;
