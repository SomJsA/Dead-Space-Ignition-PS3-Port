# Windows PowerShell 5.1 WinRT OCR, operating on extracted files only (no UI).
param(
    [Parameter(Mandatory=$true)][string]$Manifest,
    [Parameter(Mandatory=$true)][string]$Output,
    [ValidatePattern('^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$')][string]$LanguageTag='en-US'
)
$ErrorActionPreference='Stop'
if($PSVersionTable.PSEdition -ne 'Desktop'){throw 'Run with powershell.exe (Windows PowerShell 5.1), not pwsh'}
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
[void][Windows.Storage.FileAccessMode,Windows.Storage,ContentType=WindowsRuntime]
[void][Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapPixelFormat,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapAlphaMode,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$asTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetGenericArguments().Count -eq 1 -and
    $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Await-Result($Operation,[Type]$Type,[string]$Label){
    $task=$asTask.MakeGenericMethod($Type).Invoke($null,@($Operation))
    try {if(-not $task.Wait(30000)){throw 'OCR file operation exceeded 30 seconds'}}
    catch {throw ("$Label : " + $_.Exception.GetBaseException().Message)}
    return $task.Result
}
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($LanguageTag))
if(-not $engine){throw "Windows $LanguageTag OCR recognizer is unavailable"}
$Output=[IO.Path]::GetFullPath($Output)
$done=@{}
if(Test-Path -LiteralPath $Output){
    foreach($line in [IO.File]::ReadLines($Output)){
        if(-not $line.Trim()){continue}
        $row=$line | ConvertFrom-Json
        if($row.provider -ne "Windows.Media.Ocr $LanguageTag"){throw 'OCR cache language differs; choose a separate output'}
        $done[$row.file]=$row.input_sha256
    }
}
$paths=Get-Content -LiteralPath $Manifest -Raw -Encoding UTF8 | ConvertFrom-Json
$count=0
foreach($path in $paths){
    $hash=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    if($done.ContainsKey($path)){
        if($done[$path] -ne $hash){throw "Previously recognized input changed: $path"}
        continue
    }
    $stream=$null;$bitmap=$null;$converted=$null
    try {
        $file=Await-Result ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile]) "StorageFile $path"
        $stream=Await-Result ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream]) 'OpenAsync'
        $decoder=Await-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder]) 'BitmapDecoder'
        $bitmap=Await-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]) 'SoftwareBitmap'
        if($bitmap.PixelWidth -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension -or $bitmap.PixelHeight -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension){throw 'Input exceeds native OCR image dimension limit'}
        $converted=[Windows.Graphics.Imaging.SoftwareBitmap]::Convert($bitmap,[Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8,[Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied)
        $result=Await-Result ($engine.RecognizeAsync($converted)) ([Windows.Media.Ocr.OcrResult]) "Recognize $path"
        $lines=@(foreach($line in $result.Lines){
            [ordered]@{text=$line.Text;words=@(foreach($word in $line.Words){
                $b=$word.BoundingRect
                [ordered]@{text=$word.Text;box=@($b.X,$b.Y,$b.Width,$b.Height)}
            })}
        })
        $row=[ordered]@{file=$path;input_sha256=$hash;provider="Windows.Media.Ocr $LanguageTag";text=$result.Text;lines=$lines;reviewed=$false}
        [IO.File]::AppendAllText($Output,(ConvertTo-Json -InputObject $row -Depth 8 -Compress)+[Environment]::NewLine,[Text.UTF8Encoding]::new($false))
        $count++
        if($count%25 -eq 0){Write-Output "Recognized $count images (all candidates remain unreviewed)"}
    }
    finally {
        if($converted){$converted.Dispose()}
        if($bitmap){$bitmap.Dispose()}
        if($stream){$stream.Dispose()}
    }
}
Write-Output "OCR complete: $count new images, $($done.Count) unchanged cached images"
