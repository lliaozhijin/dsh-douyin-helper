# Small "getting ready" window shown while the plugin prepares Python and its packages the first time.
# It only reads a UTF-8 JSON status file written by the plugin (plugin/progress.mjs); every text it
# shows (title, message, button) comes from that file.
# ASCII only on purpose: Windows PowerShell 5.1 reads BOM-less scripts in the ANSI code page.
#   state: "work" (default) | "done" (close the window) | "error" (show the message and a close button)
#   percent: 0-100 shows a normal progress bar; missing / null shows a moving bar
param([string]$Status, [int]$Parent = 0)

$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$form = New-Object System.Windows.Forms.Form
$form.Text = 'aiWannaTikTok'
$form.ClientSize = New-Object System.Drawing.Size(470, 150)
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.StartPosition = 'CenterScreen'
$form.TopMost = $true
$form.ShowInTaskbar = $true
$form.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 9)

$label = New-Object System.Windows.Forms.Label
$label.SetBounds(18, 16, 434, 44)
$label.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 10)
$form.Controls.Add($label)

$bar = New-Object System.Windows.Forms.ProgressBar
$bar.SetBounds(18, 66, 434, 16)
$bar.Style = 'Marquee'
$bar.MarqueeAnimationSpeed = 30
$form.Controls.Add($bar)

$hint = New-Object System.Windows.Forms.Label
$hint.SetBounds(18, 90, 434, 36)
$hint.ForeColor = [System.Drawing.Color]::DimGray
$form.Controls.Add($hint)

$button = New-Object System.Windows.Forms.Button
$button.SetBounds(362, 112, 90, 28)
$button.Visible = $false
$button.Add_Click({ $form.Close() })
$form.Controls.Add($button)

$script:failed = $false
$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 500
$timer.Add_Tick({
    if ($Parent -gt 0 -and -not (Get-Process -Id $Parent -ErrorAction SilentlyContinue)) { $form.Close(); return }
    if ($script:failed) { return }
    try { $raw = [System.IO.File]::ReadAllText($Status, [System.Text.Encoding]::UTF8) } catch { return }
    try { $s = $raw | ConvertFrom-Json } catch { return }
    if (-not $s) { return }
    if ($s.title) { $form.Text = [string]$s.title }
    if ($s.text) { $label.Text = [string]$s.text }
    $hint.Text = [string]$s.hint
    if ($s.state -eq 'done') { $form.Close(); return }
    if ($s.state -eq 'error') {
        $script:failed = $true
        $bar.Visible = $false
        $label.ForeColor = [System.Drawing.Color]::Firebrick
        $label.SetBounds(18, 16, 434, 66)
        $hint.SetBounds(18, 84, 330, 56)
        $button.Text = [string]$s.button
        $button.Visible = $true
        $form.Activate()
        return
    }
    if ($null -ne $s.percent) {
        $bar.Style = 'Continuous'
        $bar.Value = [Math]::Max(0, [Math]::Min(100, [int]$s.percent))
    } elseif ($bar.Style -ne 'Marquee') {
        $bar.Style = 'Marquee'
    }
})
$timer.Start()
[void]$form.ShowDialog()
