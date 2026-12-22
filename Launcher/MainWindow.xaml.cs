using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Microsoft.Win32;

namespace WuWaRusLauncher;

public sealed class FontOption
{
    public string DisplayName { get; set; } = "";
    public string FilePath { get; set; } = "";
    public override string ToString() => DisplayName;
}

public partial class MainWindow : Window
{
    private readonly string _baseDir;
    private readonly string _paksDir;
    private readonly string _fontsDir;
    private readonly string _extractedDir;
    private readonly string _configPath;
    private string? _savedFontFile;
    private bool _loadingFonts;

    public MainWindow()
    {
        InitializeComponent();
        _baseDir = ResolveBaseDir();
        _paksDir = Path.Combine(_baseDir, "paks");
        _fontsDir = Path.Combine(_baseDir, "fonts");
        _extractedDir = Path.Combine(_baseDir, "extracted");
        _configPath = Path.Combine(_baseDir, "launcher_config.json");

        LoadConfigOrDetect();
        LoadFontOptions(_savedFontFile);
        RefreshInfo();
    }

    private static string ResolveBaseDir()
    {
        var exeDir = AppContext.BaseDirectory;
        if (Directory.Exists(Path.Combine(exeDir, "paks")))
            return exeDir;
        var parent = Directory.GetParent(exeDir)?.FullName;
        if (parent != null && Directory.Exists(Path.Combine(parent, "paks")))
            return parent;
        return @"c:\rusif";
    }

    private void LoadConfigOrDetect()
    {
        string? savedPath = null;
        if (File.Exists(_configPath))
        {
            try
            {
                var doc = JsonDocument.Parse(File.ReadAllText(_configPath));
                if (doc.RootElement.TryGetProperty("GameRoot", out var prop))
                    savedPath = prop.GetString();
                if (doc.RootElement.TryGetProperty("InstallMountLang", out var mProp))
                    InstallMountLangCheck.IsChecked = mProp.GetBoolean();
                if (doc.RootElement.TryGetProperty("InstallMods", out var modsProp))
                    InstallModsCheck.IsChecked = modsProp.GetBoolean();
                if (doc.RootElement.TryGetProperty("SelectedFont", out var fProp))
                    _savedFontFile = fProp.GetString();
            }
            catch { }
        }

        GamePathBox.Text = !string.IsNullOrEmpty(savedPath) && Directory.Exists(savedPath)
            ? savedPath
            : PakHelper.FindGameRoot() ?? "";
    }

    private void SaveConfig()
    {
        var selected = FontComboBox.SelectedItem as FontOption;
        var json = JsonSerializer.Serialize(new
        {
            GameRoot = GamePathBox.Text.Trim(),
            InstallMountLang = InstallMountLangCheck.IsChecked == true,
            InstallMods = InstallModsCheck.IsChecked == true,
            SelectedFont = selected != null && !string.IsNullOrEmpty(selected.FilePath)
                ? Path.GetFileName(selected.FilePath)
                : ""
        }, new JsonSerializerOptions { WriteIndented = true });
        File.WriteAllText(_configPath, json);
    }

    private static string GetFriendlyFontName(string filePath)
    {
        var name = Path.GetFileNameWithoutExtension(filePath);
        return name.ToLowerInvariant() switch
        {
            "genshin_hywenhei" => "Genshin Impact (HYWenHei, кириллица)",
            "default_h7gbkheavy_ru" => "Стандартный (H7GBKHeavy, кириллица)",
            _ => name
        };
    }

    private void LoadFontOptions(string? selectFileName)
    {
        _loadingFonts = true;
        try
        {
            Directory.CreateDirectory(_fontsDir);
            var options = new List<FontOption>();

            var fontFiles = Directory.GetFiles(_fontsDir)
                .Where(f =>
                {
                    var ext = Path.GetExtension(f).ToLowerInvariant();
                    return ext is ".ttf" or ".otf" or ".ufont";
                })
                .OrderBy(f =>
                {
                    var low = Path.GetFileName(f).ToLowerInvariant();
                    if (low == "default_h7gbkheavy_ru.ttf") return 0;
                    if (low == "genshin_hywenhei.ttf") return 1;
                    return 2;
                })
                .ThenBy(f => Path.GetFileName(f), StringComparer.OrdinalIgnoreCase)
                .ToList();

            foreach (var f in fontFiles)
            {
                options.Add(new FontOption
                {
                    DisplayName = GetFriendlyFontName(f),
                    FilePath = f
                });
            }

            if (options.Count == 0)
            {
                options.Add(new FontOption
                {
                    DisplayName = "Текущий из pakchunk0_10001_P.pak",
                    FilePath = ""
                });
            }

            FontComboBox.ItemsSource = options;
            FontOption? toSelect = null;
            if (!string.IsNullOrEmpty(selectFileName))
            {
                toSelect = options.FirstOrDefault(o =>
                    !string.IsNullOrEmpty(o.FilePath) &&
                    string.Equals(Path.GetFileName(o.FilePath), selectFileName, StringComparison.OrdinalIgnoreCase));
            }
            FontComboBox.SelectedItem = toSelect ?? options[0];
        }
        finally
        {
            _loadingFonts = false;
        }
        UpdateFontPreview();
    }

    private void UpdateFontPreview()
    {
        var opt = FontComboBox.SelectedItem as FontOption;
        if (opt == null || string.IsNullOrEmpty(opt.FilePath) || !File.Exists(opt.FilePath))
        {
            FontPreviewText.FontFamily = new FontFamily("Segoe UI");
            FontStatusText.Text = "Будет использован готовый pakchunk0-WindowsNoEditor_10001_P.pak из папки paks.";
            FontStatusText.Foreground = new SolidColorBrush(Color.FromRgb(156, 163, 175));
            return;
        }

        try
        {
            var sizeMb = new FileInfo(opt.FilePath).Length / (1024.0 * 1024.0);
            var ext = Path.GetExtension(opt.FilePath).ToLowerInvariant();
            if (ext is ".ttf" or ".otf")
            {
                var uri = new Uri(opt.FilePath);
                var gt = new GlyphTypeface(uri);
                var famName = gt.FamilyNames.Values.FirstOrDefault() ?? Path.GetFileNameWithoutExtension(opt.FilePath);

                // Verify Cyrillic glyph coverage (А-Я, а-я, Ё, ё)
                var cmap = gt.CharacterToGlyphMap;
                int missingCyr = 0;
                for (int cp = 0x0410; cp <= 0x044F; cp++)
                    if (!cmap.ContainsKey(cp)) missingCyr++;
                if (!cmap.ContainsKey(0x0401)) missingCyr++;
                if (!cmap.ContainsKey(0x0451)) missingCyr++;

                var dirUri = new Uri(Path.GetDirectoryName(opt.FilePath)! + Path.DirectorySeparatorChar);
                var ff = Fonts.GetFontFamilies(dirUri)
                    .FirstOrDefault(f => f.Source.Contains(famName, StringComparison.OrdinalIgnoreCase))
                    ?? new FontFamily(dirUri, $"./#{famName}");
                FontPreviewText.FontFamily = ff;

                if (missingCyr == 0)
                {
                    FontStatusText.Text = $"{famName} • {sizeMb:F1} МБ • Кириллица: полная (А-Я, а-я, Ё, ё)";
                    FontStatusText.Foreground = new SolidColorBrush(Color.FromRgb(134, 239, 172));
                }
                else
                {
                    FontStatusText.Text = $"Внимание: {famName} • {sizeMb:F1} МБ • Отсутствует {missingCyr} кириллических символов!";
                    FontStatusText.Foreground = new SolidColorBrush(Color.FromRgb(252, 165, 165));
                }
            }
            else
            {
                FontPreviewText.FontFamily = new FontFamily("Segoe UI");
                FontStatusText.Text = $"{Path.GetFileName(opt.FilePath)} • {sizeMb:F1} МБ (предпросмотр недоступен для .ufont)";
                FontStatusText.Foreground = new SolidColorBrush(Color.FromRgb(156, 163, 175));
            }
        }
        catch (Exception ex)
        {
            FontPreviewText.FontFamily = new FontFamily("Segoe UI");
            FontStatusText.Text = $"Предпросмотр недоступен: {ex.Message}";
            FontStatusText.Foreground = new SolidColorBrush(Color.FromRgb(251, 191, 36));
        }
    }

    private void FontComboBox_SelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        if (_loadingFonts) return;
        UpdateFontPreview();
        SaveConfig();
    }

    private void AddFont_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new OpenFileDialog
        {
            Title = "Выберите свой шрифт для игры (.ttf, .otf, .ufont)",
            Filter = "Шрифты (*.ttf;*.otf;*.ufont)|*.ttf;*.otf;*.ufont|Все файлы (*.*)|*.*"
        };
        if (dlg.ShowDialog() != true) return;

        try
        {
            var bytes = File.ReadAllBytes(dlg.FileName);
            if (!PakHelper.IsValidFontBytes(bytes))
            {
                Log($"Ошибка: файл '{Path.GetFileName(dlg.FileName)}' не похож на TTF/OTF шрифт.");
                return;
            }
            Directory.CreateDirectory(_fontsDir);
            var fileName = Path.GetFileName(dlg.FileName);
            var dst = Path.Combine(_fontsDir, fileName);
            if (!string.Equals(Path.GetFullPath(dlg.FileName), Path.GetFullPath(dst), StringComparison.OrdinalIgnoreCase))
            {
                File.Copy(dlg.FileName, dst, overwrite: true);
            }
            Log($"Добавлен шрифт: {fileName}");
            LoadFontOptions(fileName);
            SaveConfig();
        }
        catch (Exception ex)
        {
            Log($"Ошибка добавления шрифта: {ex.Message}");
        }
    }

    private void OpenFontsDir_Click(object sender, RoutedEventArgs e)
    {
        Directory.CreateDirectory(_fontsDir);
        Process.Start(new ProcessStartInfo("explorer.exe", _fontsDir) { UseShellExecute = true });
    }

    private void RefreshInfo()
    {
        var root = GamePathBox.Text.Trim();
        var ver = Directory.Exists(root) ? PakHelper.FindLatestResourceVersion(root) : null;
        var pakCount = Directory.Exists(_paksDir) ? Directory.GetFiles(_paksDir, "*.pak").Length : 0;

        bool installed = false;
        if (ver != null)
        {
            var mf = Path.Combine(root, "Client", "Saved", "Resources", ver, "Mount", "MountLang_en.txt");
            if (File.Exists(mf))
                installed = File.ReadAllText(mf).Contains("Lang_en/RU/", StringComparison.OrdinalIgnoreCase);
        }

        VersionInfoText.Text = ver != null
            ? $"Версия ресурсов: {ver} | Локальных паков: {pakCount} | Статус: {(installed ? "установлен" : "не установлен")}"
            : $"Версия ресурсов не найдена | Локальных паков: {pakCount}";
    }

    private void Log(string msg)
    {
        Dispatcher.Invoke(() =>
        {
            LogBox.AppendText($"[{DateTime.Now:HH:mm:ss}] {msg}{Environment.NewLine}");
            LogBox.ScrollToEnd();
        });
    }

    private void BrowseGame_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new OpenFolderDialog { Title = "Выберите папку 'Wuthering Waves Game'" };
        if (dlg.ShowDialog() == true)
        {
            GamePathBox.Text = dlg.FolderName;
            SaveConfig();
            RefreshInfo();
        }
    }

    private async void Install_Click(object sender, RoutedEventArgs e)
    {
        var root = GamePathBox.Text.Trim();
        if (!Directory.Exists(root))
        {
            Log("Ошибка: укажите корректную папку игры.");
            return;
        }
        if (!Directory.Exists(_paksDir))
        {
            Log($"Ошибка: не найдена папка {_paksDir}");
            return;
        }

        bool useMount = InstallMountLangCheck.IsChecked == true;
        bool useMods = InstallModsCheck.IsChecked == true;
        if (!useMount && !useMods)
        {
            Log("Выберите хотя бы один способ установки.");
            return;
        }

        string? ver = null;
        if (useMount)
        {
            ver = PakHelper.FindLatestResourceVersion(root);
            if (ver == null)
            {
                Log("Ошибка: не найдена папка Client\\Saved\\Resources\\<версия>\\Mount\\MountLang_en.txt.");
                return;
            }
        }

        var selectedFont = FontComboBox.SelectedItem as FontOption;
        SaveConfig();
        SetBusy(true);
        try
        {
            await Task.Run(() =>
            {
                if (selectedFont != null && !string.IsNullOrEmpty(selectedFont.FilePath) && File.Exists(selectedFont.FilePath))
                {
                    var fontPakPath = Path.Combine(_paksDir, "pakchunk0-WindowsNoEditor_10001_P.pak");
                    Log($"Упаковка шрифта '{selectedFont.DisplayName}'...");
                    PakHelper.BuildFontPak(selectedFont.FilePath, fontPakPath);
                    Log($"Готов пак шрифта: {Path.GetFileName(fontPakPath)} ({new FileInfo(fontPakPath).Length:N0} Б)");
                }
                if (useMount && ver != null)
                    PakHelper.InstallViaMountLang(root, ver, _paksDir, Log);
                if (useMods)
                    PakHelper.InstallToMods(root, _paksDir, Log);
            });
            Log("Русификатор успешно установлен! Можно запускать игру обычным способом.");
        }
        catch (Exception ex)
        {
            Log($"Ошибка установки: {ex.Message}");
        }
        finally
        {
            SetBusy(false);
            RefreshInfo();
        }
    }

    private async void Extract_Click(object sender, RoutedEventArgs e)
    {
        if (!Directory.Exists(_paksDir))
        {
            Log($"Ошибка: не найдена папка {_paksDir}");
            return;
        }
        SetBusy(true);
        try
        {
            int count = await Task.Run(() => PakHelper.ExtractAllPaks(_paksDir, _extractedDir, Log));
            Log($"Готово! Распаковано файлов: {count} -> {_extractedDir}");
        }
        catch (Exception ex)
        {
            Log($"Ошибка распаковки: {ex.Message}");
        }
        finally
        {
            SetBusy(false);
        }
    }

    private void Uninstall_Click(object sender, RoutedEventArgs e)
    {
        var root = GamePathBox.Text.Trim();
        var ver = Directory.Exists(root) ? PakHelper.FindLatestResourceVersion(root) : null;
        try
        {
            PakHelper.UninstallAll(root, ver, Log);
            Log("Русификатор удалён.");
        }
        catch (Exception ex)
        {
            Log($"Ошибка: {ex.Message}");
        }
        RefreshInfo();
    }

    private void SetBusy(bool busy)
    {
        InstallBtn.IsEnabled = !busy;
        ExtractBtn.IsEnabled = !busy;
        UninstallBtn.IsEnabled = !busy;
        FontComboBox.IsEnabled = !busy;
    }
}
