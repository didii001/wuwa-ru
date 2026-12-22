using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Text;

namespace WuWaRusLauncher;

public static class PakHelper
{
    public static string? FindGameRoot()
    {
        var candidates = new[]
        {
            @"E:\SteamLibrary\steamapps\common\Wuthering Waves\Wuthering Waves Game",
            @"C:\Program Files (x86)\Steam\steamapps\common\Wuthering Waves\Wuthering Waves Game",
            @"D:\SteamLibrary\steamapps\common\Wuthering Waves\Wuthering Waves Game",
            @"C:\Wuthering Waves\Wuthering Waves Game",
            @"D:\Wuthering Waves\Wuthering Waves Game",
        };

        foreach (var path in candidates)
        {
            if (File.Exists(Path.Combine(path, "Client", "Binaries", "Win64", "Client-Win64-Shipping.exe")))
                return path;
        }
        return null;
    }

    public static string? FindLatestResourceVersion(string gameRoot)
    {
        var resDir = Path.Combine(gameRoot, "Client", "Saved", "Resources");
        if (!Directory.Exists(resDir)) return null;

        var dirs = Directory.GetDirectories(resDir)
            .Select(Path.GetFileName)
            .Where(name => !string.IsNullOrEmpty(name) && char.IsDigit(name[0]) &&
                           File.Exists(Path.Combine(resDir, name, "Mount", "MountLang_en.txt")))
            .OrderByDescending(name => Version.TryParse(name, out var v) ? v : new Version(0, 0))
            .ThenByDescending(name => name, StringComparer.OrdinalIgnoreCase)
            .ToList();

        return dirs.FirstOrDefault();
    }

    public static string ComputeSha1(string filePath)
    {
        using var fs = File.OpenRead(filePath);
        return Convert.ToHexString(SHA1.HashData(fs));
    }

    public static string ComputeIndexSha1(string pakPath)
    {
        using var fs = File.OpenRead(pakPath);
        using var br = new BinaryReader(fs);
        fs.Seek(-204, SeekOrigin.End);
        uint magic = br.ReadUInt32();
        if (magic != 0x5A6F12E1) return ComputeSha1(pakPath);
        br.ReadInt32(); // version
        br.ReadInt64(); // indexOffset
        br.ReadInt64(); // indexSize
        return Convert.ToHexString(br.ReadBytes(20));
    }

    public static void InstallViaMountLang(string gameRoot, string version, string paksDir, Action<string> log)
    {
        var verDir = Path.Combine(gameRoot, "Client", "Saved", "Resources", version);
        var ruDir = Path.Combine(verDir, "Lang_en", "RU");
        var mountFile = Path.Combine(verDir, "Mount", "MountLang_en.txt");
        var bakFile = mountFile + ".bak";

        if (!File.Exists(mountFile))
            throw new FileNotFoundException("Не найден MountLang_en.txt", mountFile);

        var currentLines = File.ReadAllLines(mountFile, Encoding.UTF8);
        bool alreadyPatched = currentLines.Any(l => l.StartsWith("Lang_en/RU/", StringComparison.OrdinalIgnoreCase));
        if (!alreadyPatched)
        {
            File.Copy(mountFile, bakFile, overwrite: true);
            log($"Сохранён бэкап чистого {Path.GetFileName(mountFile)} -> {Path.GetFileName(bakFile)}");
        }
        else if (!File.Exists(bakFile))
        {
            var clean = currentLines.Where(l => !l.StartsWith("Lang_en/RU/", StringComparison.OrdinalIgnoreCase)).ToList();
            File.WriteAllLines(bakFile, clean, new UTF8Encoding(false));
            log($"Восстановлен бэкап {Path.GetFileName(bakFile)} (без строк RU).");
        }

        Directory.CreateDirectory(ruDir);
        var pakFiles = Directory.GetFiles(paksDir, "*.pak").OrderBy(f => f).ToList();
        if (pakFiles.Count == 0)
            throw new InvalidOperationException("В папке paks нет .pak файлов.");

        var officialSig = FindOfficialSig(verDir);
        if (officialSig == null)
            throw new FileNotFoundException("Не найден ни один официальный .sig файл в Lang_en / Resource для привязки к MountLang_en.txt.");
        var sigSha1 = ComputeSha1(officialSig);
        log($"Используется официальная подпись: {Path.GetRelativePath(verDir, officialSig)}");

        var mountLines = new List<string>();
        int priority = 10000;
        foreach (var src in pakFiles)
        {
            var fileName = Path.GetFileName(src);
            var dst = Path.Combine(ruDir, fileName);
            var srcSha1 = ComputeSha1(src);
            if (!File.Exists(dst) || !string.Equals(ComputeSha1(dst), srcSha1, StringComparison.OrdinalIgnoreCase))
            {
                File.Copy(src, dst, overwrite: true);
                log($"Скопирован: Lang_en/RU/{fileName}");
            }
            else
            {
                log($"Актуален: Lang_en/RU/{fileName}");
            }

            var nameNoExt = Path.GetFileNameWithoutExtension(fileName);
            var dstSig = Path.Combine(ruDir, nameNoExt + ".sig");
            if (!File.Exists(dstSig) || !string.Equals(ComputeSha1(dstSig), sigSha1, StringComparison.OrdinalIgnoreCase))
            {
                File.Copy(officialSig, dstSig, overwrite: true);
                log($"Скопирован: Lang_en/RU/{nameNoExt}.sig");
            }

            mountLines.Add($"Lang_en/RU/{nameNoExt},{priority},{srcSha1},{sigSha1},,");
            priority++;
        }

        var baseLines = File.ReadAllLines(bakFile, Encoding.UTF8).ToList();
        var result = new List<string>();
        bool inserted = false;
        foreach (var line in baseLines)
        {
            if (line.Trim().Equals("::Del::", StringComparison.OrdinalIgnoreCase))
            {
                result.AddRange(mountLines);
                inserted = true;
            }
            if (!line.StartsWith("Lang_en/RU/", StringComparison.OrdinalIgnoreCase))
                result.Add(line);
        }
        if (!inserted)
            result.AddRange(mountLines);

        File.WriteAllText(mountFile, string.Join("\n", result) + "\n", new UTF8Encoding(false));
        log($"Обновлён MountLang_en.txt ({mountLines.Count} паков смонтировано).");
    }

    private static string? FindOfficialSig(string verDir)
    {
        var langEnDir = Path.Combine(verDir, "Lang_en");
        if (Directory.Exists(langEnDir))
        {
            var langSigs = Directory.GetFiles(langEnDir, "*.sig", SearchOption.AllDirectories)
                .Where(p => !Path.GetRelativePath(langEnDir, p).StartsWith("RU" + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
                .OrderBy(p => new FileInfo(p).Length)
                .FirstOrDefault();
            if (langSigs != null) return langSigs;
        }

        var resDir = Path.Combine(verDir, "Resource");
        if (Directory.Exists(resDir))
        {
            var resSig = Directory.GetFiles(resDir, "*.sig", SearchOption.AllDirectories)
                .OrderBy(p => new FileInfo(p).Length)
                .FirstOrDefault();
            if (resSig != null) return resSig;
        }

        return null;
    }

    public static void RestoreMountLang(string gameRoot, string version, Action<string> log)
    {
        var verDir = Path.Combine(gameRoot, "Client", "Saved", "Resources", version);
        var mountFile = Path.Combine(verDir, "Mount", "MountLang_en.txt");
        var bakFile = mountFile + ".bak";

        if (File.Exists(bakFile))
        {
            File.Copy(bakFile, mountFile, overwrite: true);
            log("MountLang_en.txt восстановлен из бэкапа.");
        }
    }

    public static void InstallToMods(string gameRoot, string paksDir, Action<string> log)
    {
        var modsDir = Path.Combine(gameRoot, "Client", "Content", "Paks", "~mods");
        Directory.CreateDirectory(modsDir);
        foreach (var src in Directory.GetFiles(paksDir, "*.pak"))
        {
            var dst = Path.Combine(modsDir, Path.GetFileName(src));
            File.Copy(src, dst, overwrite: true);
            log($"Скопирован в ~mods: {Path.GetFileName(src)}");
        }
    }

    public static void UninstallAll(string gameRoot, string? version, Action<string> log)
    {
        if (!string.IsNullOrEmpty(version))
        {
            RestoreMountLang(gameRoot, version, log);
            var ruDir = Path.Combine(gameRoot, "Client", "Saved", "Resources", version, "Lang_en", "RU");
            if (Directory.Exists(ruDir))
            {
                Directory.Delete(ruDir, recursive: true);
                log("Удалена папка Lang_en/RU.");
            }
        }

        var modsDir = Path.Combine(gameRoot, "Client", "Content", "Paks", "~mods");
        if (Directory.Exists(modsDir))
        {
            foreach (var f in Directory.GetFiles(modsDir, "pakchunk0-WindowsNoEditor_1000*_P.pak"))
            {
                File.Delete(f);
                log($"Удалён из ~mods: {Path.GetFileName(f)}");
            }
        }
    }

    public static int ExtractAllPaks(string paksDir, string outDir, Action<string> log)
    {
        int total = 0;
        Directory.CreateDirectory(outDir);

        foreach (var pakPath in Directory.GetFiles(paksDir, "*.pak"))
        {
            log($"Распаковка {Path.GetFileName(pakPath)}...");
            using var fs = File.OpenRead(pakPath);
            using var br = new BinaryReader(fs);
            fs.Seek(-204, SeekOrigin.End);
            uint magic = br.ReadUInt32();
            if (magic != 0x5A6F12E1)
            {
                log($"  Пропуск (неизвестный формат): {Path.GetFileName(pakPath)}");
                continue;
            }
            br.ReadInt32(); // version
            long indexOffset = br.ReadInt64();
            br.ReadInt64(); // indexSize

            fs.Seek(indexOffset, SeekOrigin.Begin);
            ReadFString(br); // mount
            br.ReadInt32(); // numEntries
            br.ReadUInt64(); // seed
            if (br.ReadInt32() != 0) { br.ReadInt64(); br.ReadInt64(); br.ReadBytes(20); }
            long fullDirOffset = 0;
            if (br.ReadInt32() != 0) { fullDirOffset = br.ReadInt64(); br.ReadInt64(); br.ReadBytes(20); }
            int encodedSize = br.ReadInt32();
            var encodedEntries = br.ReadBytes(encodedSize);

            var entries = new List<(string path, uint encOffset)>();
            fs.Seek(fullDirOffset, SeekOrigin.Begin);
            int dirCount = br.ReadInt32();
            for (int i = 0; i < dirCount; i++)
            {
                string dirName = ReadFString(br);
                int fileCount = br.ReadInt32();
                for (int j = 0; j < fileCount; j++)
                {
                    string fileName = ReadFString(br);
                    uint encOff = br.ReadUInt32();
                    entries.Add((dirName + fileName, encOff));
                }
            }

            foreach (var (relPath, encOff) in entries)
            {
                int p = (int)encOff;
                uint offset = BitConverter.ToUInt32(encodedEntries, p + 9);

                fs.Seek(offset, SeekOrigin.Begin);
                br.ReadInt64(); // pos
                br.ReadInt64(); // size
                long hUncomp = br.ReadInt64();
                int hCompMethod = br.ReadInt32();
                br.ReadBytes(20);
                var blocks = new List<(long start, long end)>();
                if (hCompMethod != 0)
                {
                    uint blockCount = br.ReadUInt32();
                    for (int b = 0; b < blockCount; b++)
                        blocks.Add((br.ReadInt64(), br.ReadInt64()));
                }
                br.ReadByte();
                br.ReadUInt32();

                byte[] outData;
                if (hCompMethod == 0)
                {
                    outData = br.ReadBytes((int)hUncomp);
                }
                else
                {
                    using var ms = new MemoryStream();
                    foreach (var (bStart, bEnd) in blocks)
                    {
                        fs.Seek(offset + bStart, SeekOrigin.Begin);
                        var compBuf = br.ReadBytes((int)(bEnd - bStart));
                        using var cms = new MemoryStream(compBuf);
                        using var z = new ZLibStream(cms, CompressionMode.Decompress);
                        z.CopyTo(ms);
                    }
                    outData = ms.ToArray();
                }

                var dest = Path.Combine(outDir, relPath.Replace('/', Path.DirectorySeparatorChar));
                Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
                File.WriteAllBytes(dest, outData);
                total++;
            }
        }
        return total;
    }

    private static string ReadFString(BinaryReader br)
    {
        int len = br.ReadInt32();
        if (len == 0) return "";
        if (len > 0) return Encoding.UTF8.GetString(br.ReadBytes(len), 0, len - 1);
        return Encoding.Unicode.GetString(br.ReadBytes(-len * 2), 0, (-len - 1) * 2);
    }

    public static bool IsValidFontBytes(byte[] data)
    {
        if (data.Length < 12) return false;
        // TrueType (00 01 00 00), OpenType CFF (OTTO), Apple TrueType (true / typ1), TTC (ttcf)
        return (data[0] == 0x00 && data[1] == 0x01 && data[2] == 0x00 && data[3] == 0x00) ||
               (data[0] == 'O' && data[1] == 'T' && data[2] == 'T' && data[3] == 'O') ||
               (data[0] == 't' && data[1] == 'r' && data[2] == 'u' && data[3] == 'e') ||
               (data[0] == 't' && data[1] == 'y' && data[2] == 'p' && data[3] == '1') ||
               (data[0] == 't' && data[1] == 't' && data[2] == 'c' && data[3] == 'f');
    }

    public static ulong Fnv64PathHash(string path, ulong seed = 0)
    {
        var data = Encoding.Unicode.GetBytes(path.ToLowerInvariant());
        ulong h = unchecked(0xCBF29CE484222325UL + seed);
        foreach (byte b in data)
        {
            h ^= b;
            h = unchecked(h * 0x00000100000001B3UL);
        }
        return h;
    }

    private static void WriteFString(BinaryWriter bw, string s)
    {
        var enc = Encoding.UTF8.GetBytes(s);
        bw.Write(enc.Length + 1);
        bw.Write(enc);
        bw.Write((byte)0);
    }

    /// <summary>
    /// Packs a raw TTF/OTF/UFONT file into an uncompressed UE4 Pak v12 archive
    /// overriding Client/Content/Aki/UI/Framework/LGUI/Font/H7GBKHeavy.ufont.
    /// </summary>
    public static void BuildFontPak(string fontPath, string outPakPath, string internalPath = "Client/Content/Aki/UI/Framework/LGUI/Font/H7GBKHeavy.ufont")
    {
        var data = File.ReadAllBytes(fontPath);
        if (!IsValidFontBytes(data))
            throw new InvalidDataException($"Файл не является корректным шрифтом TTF/OTF: {Path.GetFileName(fontPath)}");

        var sha1 = SHA1.HashData(data);
        long size = data.Length;
        if (size > uint.MaxValue)
            throw new InvalidDataException("Файл шрифта превышает 4 ГБ.");

        var outDir = Path.GetDirectoryName(Path.GetFullPath(outPakPath));
        if (!string.IsNullOrEmpty(outDir))
            Directory.CreateDirectory(outDir);

        var tempPak = outPakPath + ".tmp";
        using (var fs = File.Create(tempPak))
        using (var bw = new BinaryWriter(fs))
        {
            // Entry header (uncompressed, unencrypted, 53 bytes)
            bw.Write(0L);           // pos = 0 (inline)
            bw.Write(size);         // size
            bw.Write(size);         // uncompressedSize
            bw.Write(0);            // compressionMethod = 0
            bw.Write(sha1);         // 20-byte SHA-1
            bw.Write((byte)0);      // flags = 0
            bw.Write(0U);           // compressionBlockSize = 0
            bw.Write(data);

            long idxOffset = fs.Position;

            // Encoded entry (WuWa Pak v12 compact entry: 13 bytes)
            byte[] encodedEntries;
            using (var ms = new MemoryStream())
            using (var ebw = new BinaryWriter(ms))
            {
                ebw.Write(0xE0000000U);
                ebw.Write((byte)0);
                ebw.Write((uint)size);
                ebw.Write(0U); // entry offset in pak
                encodedEntries = ms.ToArray();
            }

            // PathHashIndex
            byte[] phBuf;
            using (var ms = new MemoryStream())
            using (var pbw = new BinaryWriter(ms))
            {
                pbw.Write(1);
                pbw.Write(Fnv64PathHash(internalPath, 0));
                pbw.Write(0); // enc offset
                phBuf = ms.ToArray();
            }
            var phHash = SHA1.HashData(phBuf);

            // FullDirectoryIndex
            var norm = internalPath.Replace('\\', '/');
            var parts = norm.Split('/');
            var fileName = parts[^1];
            var dirs = new List<string> { "/" };
            var cur = "";
            for (int i = 0; i < parts.Length - 1; i++)
            {
                cur += parts[i] + "/";
                dirs.Add(cur);
            }
            dirs.Sort(StringComparer.Ordinal);
            var leafDir = cur.Length > 0 ? cur : "/";

            byte[] fdBuf;
            using (var ms = new MemoryStream())
            using (var fbw = new BinaryWriter(ms))
            {
                fbw.Write(dirs.Count);
                foreach (var d in dirs)
                {
                    WriteFString(fbw, d);
                    if (d == leafDir)
                    {
                        fbw.Write(1);
                        WriteFString(fbw, fileName);
                        fbw.Write(0); // enc offset
                    }
                    else
                    {
                        fbw.Write(0);
                    }
                }
                fdBuf = ms.ToArray();
            }
            var fdHash = SHA1.HashData(fdBuf);

            byte[] BuildIndex(long pOff, long fOff)
            {
                using var ms = new MemoryStream();
                using var ibw = new BinaryWriter(ms);
                WriteFString(ibw, "../../../");
                ibw.Write(1);    // numEntries
                ibw.Write(0UL);  // pathHashSeed
                ibw.Write(1);    // hasPathHashIndex
                ibw.Write(pOff);
                ibw.Write((long)phBuf.Length);
                ibw.Write(phHash);
                ibw.Write(1);    // hasFullDirectoryIndex
                ibw.Write(fOff);
                ibw.Write((long)fdBuf.Length);
                ibw.Write(fdHash);
                ibw.Write(encodedEntries.Length);
                ibw.Write(encodedEntries);
                ibw.Write(0);    // numNonEncodedEntries
                return ms.ToArray();
            }

            var dummy = BuildIndex(0, 0);
            long idxSize = dummy.Length;
            long phOffset = idxOffset + idxSize;
            long fdOffset = phOffset + phBuf.Length;
            var idxBuf = BuildIndex(phOffset, fdOffset);
            var idxHash = SHA1.HashData(idxBuf);

            bw.Write(idxBuf);
            bw.Write(phBuf);
            bw.Write(fdBuf);

            // FPakInfo footer (221 bytes total)
            bw.Write(new byte[16]); // EncryptionKeyGuid
            bw.Write((byte)0);      // bEncryptedIndex = 0
            bw.Write(0x5A6F12E1U);  // magic
            bw.Write(12);           // version
            bw.Write(idxOffset);
            bw.Write(idxSize);
            bw.Write(idxHash);
            bw.Write(new byte[160]); // CompressionMethods (none)
        }

        File.Move(tempPak, outPakPath, overwrite: true);
    }
}
