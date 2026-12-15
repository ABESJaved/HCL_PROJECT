param(
    [Parameter(Mandatory = $true)]
    [string]$KpisJsonPath,
    [Parameter(Mandatory = $true)]
    [string]$OutDir
)

Add-Type -AssemblyName System.Drawing

if (-not (Test-Path $OutDir)) {
    New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
}

$kpis = Get-Content -Raw -Path $KpisJsonPath -Encoding UTF8 | ConvertFrom-Json

function New-Canvas {
    param([int]$Width = 1200, [int]$Height = 680)
    $bmp = New-Object System.Drawing.Bitmap $Width, $Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.Clear([System.Drawing.Color]::FromArgb(248, 250, 252))
    return @{ Bmp = $bmp; G = $g; W = $Width; H = $Height }
}

function Draw-Header {
    param($G, [string]$Title, [string]$Subtitle)
    $titleFont = New-Object System.Drawing.Font("Segoe UI", 18, [System.Drawing.FontStyle]::Bold)
    $subFont = New-Object System.Drawing.Font("Segoe UI", 10.5, [System.Drawing.FontStyle]::Regular)
    $darkBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(15, 23, 42))
    $mutedBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(100, 116, 139))
    $G.DrawString($Title, $titleFont, $darkBrush, 70, 22)
    $G.DrawString($Subtitle, $subFont, $mutedBrush, 70, 56)
    $titleFont.Dispose(); $subFont.Dispose(); $darkBrush.Dispose(); $mutedBrush.Dispose()
}

function Draw-AxisLabels {
    param($G, [string]$XLabel, [string]$YLabel, [int]$W, [int]$H)
    $axisFont = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Bold)
    $brush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(51, 65, 85))
    $sf = New-Object System.Drawing.StringFormat
    $sf.Alignment = [System.Drawing.StringAlignment]::Center
    $G.DrawString($XLabel, $axisFont, $brush, ($W / 2), ($H - 34), $sf)

    $state = $G.Save()
    $G.TranslateTransform(24, ($H / 2))
    $G.RotateTransform(-90)
    $G.DrawString($YLabel, $axisFont, $brush, 0, 0, $sf)
    $G.Restore($state)
    $axisFont.Dispose(); $brush.Dispose(); $sf.Dispose()
}

# -----------------------------------------------------------------------------
# Chart 1: Monthly Hiring Trend (2024-01 to 2026-12)
# -----------------------------------------------------------------------------
$c1 = New-Canvas
$g = $c1.G
Draw-Header $g "Monthly Hiring Trend (2024-01 to 2026-12)" "Validated hires per calendar month (future 2027 offers excluded as of 2026-12-15)"
Draw-AxisLabels $g "Hire Month (YYYY-MM)" "Monthly Hires (Count)" $c1.W $c1.H

$left = 95; $top = 105; $right = 1135; $bottom = 590
$pw = $right - $left; $ph = $bottom - $top
$months = $kpis.monthly_hiring_trends
$maxHires = 12
$gridPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(226, 232, 240), 1)
$axisPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(71, 85, 105), 1.5)
$tickFont = New-Object System.Drawing.Font("Segoe UI", 9)
$tickBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(71, 85, 105))

for ($yVal = 0; $yVal -le $maxHires; $yVal += 2) {
    $yPos = $bottom - ($yVal / $maxHires) * $ph
    $g.DrawLine($gridPen, $left, $yPos, $right, $yPos)
    $g.DrawString("$yVal", $tickFont, $tickBrush, ($left - 28), ($yPos - 8))
}
$g.DrawLine($axisPen, $left, $top, $left, $bottom)
$g.DrawLine($axisPen, $left, $bottom, $right, $bottom)

$barBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(37, 99, 235))
$linePen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(217, 119, 6), 2.5)
$step = $pw / $months.Count
$barW = [Math]::Max(8, $step * 0.64)
$pts = New-Object System.Collections.Generic.List[System.Drawing.PointF]

for ($i = 0; $i -lt $months.Count; $i++) {
    $m = $months[$i]
    $bh = ($m.monthly_hires / $maxHires) * $ph
    $x = $left + $i * $step + ($step - $barW) / 2
    $y = $bottom - $bh
    $g.FillRectangle($barBrush, [float]$x, [float]$y, [float]$barW, [float]$bh)
    $pts.Add((New-Object System.Drawing.PointF([float]($x + $barW / 2), [float]$y)))

    if ($i -eq 0 -or $i -eq ($months.Count - 1) -or ($i % 5 -eq 0)) {
        $g.DrawString($m.hire_month, $tickFont, $tickBrush, [float]($x - 10), [float]($bottom + 8))
    }
}
$g.DrawLines($linePen, $pts.ToArray())
$c1.Bmp.Save((Join-Path $OutDir "01_monthly_hiring_trend.png"), [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $c1.Bmp.Dispose()

# -----------------------------------------------------------------------------
# Chart 2: Average Base Salary by Department
# -----------------------------------------------------------------------------
$c2 = New-Canvas
$g = $c2.G
Draw-Header $g "Average Base Salary by Department (Ranked)" "SQL AVG(base_salary) verified 0.00 diff vs manual calculation | Org Avg = `$88,430"
Draw-AxisLabels $g "Average Base Salary (USD)" "Department" $c2.W $c2.H

$left = 240; $top = 110; $right = 1120; $bottom = 590
$pw = $right - $left; $ph = $bottom - $top
$depts = $kpis.department_comparison
$maxSal = 120000
for ($xVal = 0; $xVal -le $maxSal; $xVal += 20000) {
    $xPos = $left + ($xVal / $maxSal) * $pw
    $g.DrawLine($gridPen, $xPos, $top, $xPos, $bottom)
    $g.DrawString("`$$([int]($xVal/1000))k", $tickFont, $tickBrush, ($xPos - 16), ($bottom + 8))
}
$g.DrawLine($axisPen, $left, $top, $left, $bottom)
$g.DrawLine($axisPen, $left, $bottom, $right, $bottom)

# Org average dashed line
$orgX = $left + ($kpis.overall_kpis.overall_avg_base_salary / $maxSal) * $pw
$dashPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(220, 38, 38), 2)
$dashPen.DashStyle = [System.Drawing.Drawing2D.DashStyle]::Dash
$g.DrawLine($dashPen, [float]$orgX, [float]$top, [float]$orgX, [float]$bottom)
$g.DrawString("Org Avg `$88,430", $tickFont, (New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(185, 28, 28))), [float]($orgX + 6), [float]($top + 4))

$rowStep = $ph / $depts.Count
$rowH = $rowStep * 0.56
$valFont = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$deptColors = @(
    [System.Drawing.Color]::FromArgb(30, 64, 175),
    [System.Drawing.Color]::FromArgb(37, 99, 235),
    [System.Drawing.Color]::FromArgb(13, 148, 136),
    [System.Drawing.Color]::FromArgb(2, 132, 199),
    [System.Drawing.Color]::FromArgb(217, 119, 6),
    [System.Drawing.Color]::FromArgb(180, 83, 9)
)
for ($i = 0; $i -lt $depts.Count; $i++) {
    $d = $depts[$i]
    $bw = ($d.sql_avg_salary / $maxSal) * $pw
    $y = $top + $i * $rowStep + ($rowStep - $rowH) / 2
    $b = New-Object System.Drawing.SolidBrush($deptColors[$i % $deptColors.Count])
    $g.FillRectangle($b, [float]$left, [float]$y, [float]$bw, [float]$rowH)
    $g.DrawString("#$($d.dept_rank) $($d.department_name)", $valFont, $tickBrush, 52, [float]($y + 10))
    $formattedSal = [string]::Format([System.Globalization.CultureInfo]::InvariantCulture, "{0:N2}", $d.sql_avg_salary)
    $g.DrawString(("`$" + $formattedSal + " (n=$($d.headcount))"), $valFont, $tickBrush, [float]($left + $bw + 8), [float]($y + 10))
    $b.Dispose()
}
$c2.Bmp.Save((Join-Path $OutDir "02_avg_salary_by_department.png"), [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $c2.Bmp.Dispose()

# -----------------------------------------------------------------------------
# Chart 3: Headcount by Salary Band
# -----------------------------------------------------------------------------
$c3 = New-Canvas
$g = $c3.G
Draw-Header $g "Workforce Distribution by Salary Band" "69.5% of active employees (139 of 200) fall in Bands 2 & 3 (`$60k - `$109.9k)"
Draw-AxisLabels $g "Standardized Salary Band" "Employee Headcount" $c3.W $c3.H

$left = 95; $top = 110; $right = 1135; $bottom = 585
$pw = $right - $left; $ph = $bottom - $top
$bands = $kpis.salary_band_distribution
$maxBand = 100
for ($yVal = 0; $yVal -le $maxBand; $yVal += 20) {
    $yPos = $bottom - ($yVal / $maxBand) * $ph
    $g.DrawLine($gridPen, $left, $yPos, $right, $yPos)
    $g.DrawString("$yVal", $tickFont, $tickBrush, ($left - 34), ($yPos - 8))
}
$g.DrawLine($axisPen, $left, $top, $left, $bottom)
$g.DrawLine($axisPen, $left, $bottom, $right, $bottom)

$bandColors = @(
    [System.Drawing.Color]::FromArgb(56, 189, 248),
    [System.Drawing.Color]::FromArgb(37, 99, 235),
    [System.Drawing.Color]::FromArgb(13, 148, 136),
    [System.Drawing.Color]::FromArgb(245, 158, 11),
    [System.Drawing.Color]::FromArgb(225, 29, 72)
)
$bStep = $pw / $bands.Count
$bWidth = $bStep * 0.52
for ($i = 0; $i -lt $bands.Count; $i++) {
    $band = $bands[$i]
    $bh = ($band.headcount / $maxBand) * $ph
    $x = $left + $i * $bStep + ($bStep - $bWidth) / 2
    $y = $bottom - $bh
    $b = New-Object System.Drawing.SolidBrush($bandColors[$i % $bandColors.Count])
    $g.FillRectangle($b, [float]$x, [float]$y, [float]$bWidth, [float]$bh)
    $pct = [Math]::Round(($band.headcount / 200) * 100, 1)
    $g.DrawString("$($band.headcount) ($pct%)", $valFont, $tickBrush, [float]($x + 10), [float]($y - 24))
    $g.DrawString($band.salary_band_label, $tickFont, $tickBrush, [float]($x - 10), [float]($bottom + 10))
    $b.Dispose()
}
$c3.Bmp.Save((Join-Path $OutDir "03_salary_band_distribution.png"), [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $c3.Bmp.Dispose()

# -----------------------------------------------------------------------------
# Chart 4: Problem Area — Data-Quality Quarantine Breakdown & Tie Divergence
# -----------------------------------------------------------------------------
$c4 = New-Canvas
$g = $c4.G
Draw-Header $g "Problem Area Audit: Quarantined Payroll & Tie Divergence" "16 raw rows quarantined (`$930k payroll exposure) + 27 salary tie groups handled via RANK/DENSE_RANK"
Draw-AxisLabels $g "Rows Affected (Count)" "Data-Quality / Ranking Issue" $c4.W $c4.H

$left = 305; $top = 115; $right = 1110; $bottom = 585
$pw = $right - $left; $ph = $bottom - $top
$items = @(
    @{ Label = "Dept Casing/Whitespace Fixed"; Val = $kpis.data_quality.department_casing_standardized; Note = "34 normalized in place"; Color = [System.Drawing.Color]::FromArgb(2, 132, 199) },
    @{ Label = "Future Hire Dates (>2026-12-15)"; Val = $kpis.data_quality.future_hires_quarantined; Note = "6 rows (`$533k excluded)"; Color = [System.Drawing.Color]::FromArgb(225, 29, 72) },
    @{ Label = "Exact Duplicate Employee IDs"; Val = $kpis.data_quality.exact_duplicates_removed; Note = "5 rows (`$367k double-count)"; Color = [System.Drawing.Color]::FromArgb(217, 119, 6) },
    @{ Label = "Conflicting Duplicate Emp IDs"; Val = $kpis.data_quality.conflicting_duplicates_superseded; Note = "5 stale rows (`$30k delta)"; Color = [System.Drawing.Color]::FromArgb(147, 51, 234) },
    @{ Label = "Missing Education Imputed"; Val = $kpis.data_quality.missing_education_filled; Note = "4 mapped to Unspecified"; Color = [System.Drawing.Color]::FromArgb(13, 148, 136) },
    @{ Label = "Dept Salary Tie Groups (RANK!=DENSE)"; Val = $kpis.overall_kpis.salary_tie_group_count; Note = "27 tie groups (144 emp rows)"; Color = [System.Drawing.Color]::FromArgb(30, 64, 175) }
)
$maxVal = 40
for ($xVal = 0; $xVal -le $maxVal; $xVal += 10) {
    $xPos = $left + ($xVal / $maxVal) * $pw
    $g.DrawLine($gridPen, $xPos, $top, $xPos, $bottom)
    $g.DrawString("$xVal", $tickFont, $tickBrush, ($xPos - 8), ($bottom + 8))
}
$g.DrawLine($axisPen, $left, $top, $left, $bottom)
$g.DrawLine($axisPen, $left, $bottom, $right, $bottom)

$rStep = $ph / $items.Count
$rH = $rStep * 0.56
for ($i = 0; $i -lt $items.Count; $i++) {
    $it = $items[$i]
    $bw = ($it.Val / $maxVal) * $pw
    $y = $top + $i * $rStep + ($rStep - $rH) / 2
    $b = New-Object System.Drawing.SolidBrush($it.Color)
    $g.FillRectangle($b, [float]$left, [float]$y, [float]$bw, [float]$rH)
    $g.DrawString($it.Label, $valFont, $tickBrush, 48, [float]($y + 10))
    $g.DrawString($it.Note, $valFont, $tickBrush, [float]($left + $bw + 10), [float]($y + 10))
    $b.Dispose()
}
$c4.Bmp.Save((Join-Path $OutDir "04_problem_area_dq_and_ties.png"), [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $c4.Bmp.Dispose()

$gridPen.Dispose(); $axisPen.Dispose(); $tickFont.Dispose(); $tickBrush.Dispose(); $valFont.Dispose(); $dashPen.Dispose(); $barBrush.Dispose(); $linePen.Dispose()
Write-Host "Rendered 4 PNG charts in $OutDir"
