Attribute VB_Name = "QuoteDelivery"
Option Explicit
Private Const LiveTab As String = "BizDailyCatalog"
Private Const MapTab As String = "BizDailyMapping"
Private Const HybridTab As String = "PV_OffHyb_Solar_Solution_NoNet"

' Assign this macro to the delivery button on each client-facing sheet.
' Open the master workbook in native Excel and run its existing parse button first.
Public Sub DeliverSelectedQuote()
    On Error GoTo Failed
    Dim page As Worksheet, inputs As Worksheet, printRange As Range, c As Range
    Dim root As String, ref As String, pdf As String, phone As String, recipient As String
    Dim outlook As Object, draft As Object, editor As Object, msg As String
    If Not (ActiveWorkbook Is ThisWorkbook) Then Err.Raise 5, , "Activate the quote workbook."
    Set page = ActiveSheet
    If Left$(page.Name, 3) <> "PV_" Then Err.Raise 5, , "Select the client quotation sheet."
    Set inputs = ThisWorkbook.Worksheets("Input")
    ref = Trim$(CStr(inputs.Range("B5").Value2))
    If ref = "" Or ref Like "*[!0-9A-Za-z_-]*" Then Err.Raise 5, , "Check quote reference."
    phone = Trim$(CStr(inputs.Range("F9").Value2))
    If phone Like "*[!0-9]*" Or Len(phone) < 7 Or Len(phone) > 15 Then Err.Raise 5, , "Check WhatsApp number."
    recipient = Trim$(CStr(inputs.Range("D4").Value2))
    If recipient = "" Or InStr(recipient, "@") = 0 Then Err.Raise 5, , "Check client email."
    root = Environ$("ZORAYS_QUOTES_FOLDER")
    If Len(root) = 0 Then Err.Raise 5, , "Set ZORAYS_QUOTES_FOLDER to your synced Google Drive quote folder."
    If Right$(root, 1) <> "\" Then root = root & "\"
    pdf = root & ref & "_" & page.Name & ".pdf"
    If Len(Dir$(pdf)) > 0 Then Err.Raise 5, , "This PDF already exists. Use a new revision before exporting."
    If page.Name = HybridTab Then
        UpdateHybridRates page
    ElseIf MsgBox("Live refresh is unavailable for this layout. Export using existing workbook rates?", vbYesNo + vbDefaultButton2) <> vbYes Then
        Exit Sub
    End If
    page.Activate
    Application.CalculateFullRebuild
    If page.PageSetup.PrintArea = "" Then Err.Raise 5, , "Set the client print area."
    Set printRange = page.Range(page.PageSetup.PrintArea)
    For Each c In printRange.Cells
        If Not c.EntireRow.Hidden And Not c.EntireColumn.Hidden Then
            If IsError(c.Value2) Then Err.Raise 5, , "Review " & page.Name & "!" & c.Address
        End If
    Next c
    page.ExportAsFixedFormat Type:=xlTypePDF, Filename:=pdf, IgnorePrintAreas:=False
    msg = "Please find attached your Zorays Solar quotation " & ref & "."
    Set outlook = CreateObject("Outlook.Application")
    Set draft = outlook.CreateItem(0)
    draft.To = recipient
    draft.Subject = "Zorays Solar quotation " & ref
    draft.Attachments.Add pdf
    draft.Display
    Set editor = draft.GetInspector.WordEditor
    editor.Range(0, 0).InsertBefore "Dear " & inputs.Range("B4").Value2 & "," & vbCr & vbCr & msg & vbCr & vbCr
    draft.Save
    ThisWorkbook.FollowHyperlink "https://web.whatsapp.com/send?phone=" & phone & "&text=" & _
        Application.WorksheetFunction.EncodeURL("Dear " & inputs.Range("B4").Value2 & ", your Zorays Solar quotation " & ref & " is ready.")
    Exit Sub
Failed:
    MsgBox Err.Description, vbExclamation, "Quote delivery"
End Sub

Private Function RateTab(ByVal title As String) As Worksheet
    On Error Resume Next
    Set RateTab = ThisWorkbook.Worksheets(title)
    On Error GoTo 0
    If RateTab Is Nothing Then
        Set RateTab = ThisWorkbook.Worksheets.Add(After:=ThisWorkbook.Sheets(ThisWorkbook.Sheets.Count))
        RateTab.Name = title
    End If
End Function

Private Function FetchCatalog() As Variant
    Dim fs As Object, shell As Object, reader As Object, temp As String, cmd As String
    Dim script As String, result As Long, lines As Variant, parts As Variant, records() As Variant
    Dim i As Long, j As Long, reason As String
    Set fs = CreateObject("Scripting.FileSystemObject")
    Set shell = CreateObject("WScript.Shell")
    If Len(Environ$("BIZ_DAILY_API_KEY")) = 0 And Len(Environ$("EXTERNAL_CATALOG_API_KEY")) = 0 Then _
        Err.Raise 5, , "Set BIZ_DAILY_API_KEY in Windows user environment variables, then restart Excel."
    On Error GoTo FailedFetch
    temp = fs.BuildPath(fs.GetSpecialFolder(2), fs.GetTempName())
    ' Only the locally allocated output path enters the script. The key stays in the environment.
    script = "$ErrorActionPreference='Stop';try{$key=$env:BIZ_DAILY_API_KEY;if(!$key){$key=$env:EXTERNAL_CATALOG_API_KEY};"
    script = script & "$p=0;$rows=New-Object 'System.Collections.Generic.List[string]';do{"
    script = script & "$u='https://api.biz-daily.techoptionz.com/api/public/v1/catalog/items?page='+$p+'&size=50';"
    script = script & "$r=Invoke-RestMethod -Uri $u -Headers @{'X-Api-Key'=$key;'Cache-Control'='no-cache'} -MaximumRedirection 0 -TimeoutSec 20;"
    script = script & "if($null -eq $r.data -or $null -eq $r.totalPages){throw 'Invalid catalog response'};"
    script = script & "foreach($x in $r.data){$v=@($x.id,$x.sku,$x.name,$x.brand,$x.size,$x.unit,$x.rate,$x.rateUpdatedAt,$x.available,$x.currency);"
    script = script & "$rows.Add((($v|ForEach-Object{([Convert]::ToString($_,[Globalization.CultureInfo]::InvariantCulture) -replace '[\r\n\t]',' ')}) -join [char]9))};"
    script = script & "$p++}while($p -lt [int]$r.totalPages);if(!$rows.Count){throw 'Empty catalog'};"
    script = script & "[IO.File]::WriteAllLines('" & Replace(temp, "'", "''") & "',$rows,[Text.Encoding]::Unicode);exit 0"
    script = script & "}catch{if($_.Exception.Response){exit ([int]$_.Exception.Response.StatusCode)};exit 1}"
    cmd = "powershell.exe -NoProfile -NonInteractive -Command " & Chr$(34) & script & Chr$(34)
    result = shell.Run(cmd, 0, True)
    If result <> 0 Then Err.Raise 5, , "Biz Daily request failed (status " & result & "). Check connectivity and API key."
    Set reader = fs.OpenTextFile(temp, 1, False, -1)
    lines = Split(reader.ReadAll, vbCrLf)
    reader.Close
    If UBound(lines) < 1 Then Err.Raise 5, , "No catalog records received."
    ReDim records(1 To UBound(lines), 1 To 10)
    For i = 0 To UBound(lines) - 1
        parts = Split(lines(i), vbTab)
        If UBound(parts) <> 9 Then Err.Raise 5, , "Unexpected catalog columns."
        For j = 0 To 9
            records(i + 1, j + 1) = parts(j)
        Next
    Next
    fs.DeleteFile temp, True
    FetchCatalog = records
    Exit Function
FailedFetch:
    reason = Err.Description
    On Error Resume Next
    reader.Close
    If fs.FileExists(temp) Then fs.DeleteFile temp, True
    On Error GoTo 0
    Err.Raise 5, , reason
End Function

Private Sub UpdateHybridRates(ByVal page As Worksheet)
    Dim data As Variant, cat As Worksheet, mapping As Worksheet, calc As Worksheet
    Dim ids As Object, key As String, target As Range, matched As Range
    Dim addresses As Variant, starts As Variant, stops As Variant, targetRows(2) As Long
    Dim old(2) As Variant, fresh(2) As Variant, price As Double, factor As Double
    Dim i As Long, j As Long, k As Long, last As Long, item As Long, mapRow As Long
    Dim changed As Long, problem As String, label As String, missing As Boolean
    If page.Name <> HybridTab Then Err.Raise 5, , "Live equipment pricing currently supports " & HybridTab
    data = FetchCatalog()
    Set ids = CreateObject("Scripting.Dictionary")
    ids.CompareMode = vbTextCompare
    For i = 1 To UBound(data, 1)
        key = Trim$(data(i, 1))
        If key <> "" Then
            If ids.Exists(key) Then Err.Raise 5, , "Duplicate Biz Daily product ID. Refresh stopped."
            ids.Add key, i
        End If
    Next
    Set cat = RateTab(LiveTab)
    cat.UsedRange.ClearContents
    cat.Range("A1:J1").Value = Array("Product ID", "SKU", "Product", "Brand", "Size", "Unit", "Reference rate", "Rate updated", "Available", "Currency")
    With cat.Range("A2").Resize(UBound(data, 1), 10)
        .NumberFormat = "@"
        .Value2 = data
    End With
    cat.Range("K1").Value = "Retrieved (local)"
    cat.Range("K2").Value = Now
    cat.Columns("A:K").AutoFit
    Set mapping = RateTab(MapTab)
    mapping.Range("A1:D1").Value = Array("Excel description", "Biz Daily product ID", "Pricing basis (piece or watt)", "Calculation row")
    Set calc = ThisWorkbook.Worksheets("Calculations")
    Application.CalculateFullRebuild
    addresses = Array("B16", "B17", "B19")
    starts = Array(27, 2, 19)
    stops = Array(32, 9, 26)
    For j = 0 To 2
        label = CStr(page.Range(addresses(j)).Value2)
        Set matched = Nothing
        For k = starts(j) To stops(j)
            If StrComp(CStr(calc.Cells(k, 3).Value2), label, vbTextCompare) = 0 And Len(label) > 0 Then
                If Not matched Is Nothing Then Err.Raise 5, , "Ambiguous Excel description: " & label
                Set matched = calc.Cells(k, 3)
            End If
        Next
        If matched Is Nothing Then Err.Raise 5, , "Unknown Excel equipment: " & label
        targetRows(j) = matched.Row
        last = mapping.Cells(mapping.Rows.Count, 1).End(xlUp).Row
        mapRow = 0
        For k = 2 To last
            If mapping.Cells(k, 1).Value2 = label Then
                If mapRow <> 0 Then Err.Raise 5, , "Duplicate mapping for " & label
                mapRow = k
            End If
        Next
        If mapRow = 0 Then
            mapRow = last + 1
            mapping.Cells(mapRow, 1).Value2 = label
            mapping.Cells(mapRow, 4).Value2 = matched.Row
        End If
        key = Trim$(CStr(mapping.Cells(mapRow, 2).Value2))
        If key = "" Or Len(mapping.Cells(mapRow, 3).Value2) = 0 Then
            missing = True
        Else
            If Not ids.Exists(key) Then Err.Raise 5, , "Mapped ID missing from current catalog: " & label
            item = ids(key)
            If LCase$(data(item, 9)) = "false" Then Err.Raise 5, , "Product marked unavailable: " & label
            If data(item, 10) <> "" And UCase$(data(item, 10)) <> "PKR" Then Err.Raise 5, , "Expected PKR for " & label
            If Not IsNumeric(Replace(data(item, 7), ".", Application.International(xlDecimalSeparator))) Then Err.Raise 5, , "Invalid price for " & label
            price = Val(data(item, 7))
            If price <= 0 Then Err.Raise 5, , "No positive reference rate for " & label
            Select Case LCase$(Trim$(mapping.Cells(mapRow, 3).Value2))
                Case "piece": factor = 1
                Case "watt"
                    If j <> 0 Then Err.Raise 5, , "Per-watt basis is supported for panels only."
                    factor = CDbl(calc.Cells(matched.Row, 2).Value2)
                Case Else: Err.Raise 5, , "Enter piece or watt for " & label
            End Select
            Set target = calc.Cells(matched.Row, 4)
            old(j) = target.Formula
            ' Keep the workbook's effective margin divisor and module cost rounding.
            fresh(j) = "=" & Trim$(Str$(price * factor))
            If InStr(1, CStr(old(j)), "CEILING(", vbTextCompare) > 0 Then fresh(j) = "=CEILING(" & Mid$(fresh(j), 2) & ",100)"
            If InStr(1, Replace(CStr(old(j)), "$", ""), "/C1", vbTextCompare) > 0 Then fresh(j) = fresh(j) & "/C1"
        End If
    Next
    mapping.Columns("A:D").AutoFit
    If missing Then
        mapping.Activate
        Err.Raise 5, , "Catalog downloaded. Fill columns B and C in BizDailyMapping using the exact product IDs from BizDailyCatalog, then refresh again."
    End If
    On Error GoTo Rollback
    For j = 0 To 2
        calc.Cells(targetRows(j), 4).Formula = fresh(j)
        changed = j + 1
    Next
    page.Activate
    Application.CalculateFullRebuild
    For Each target In page.Range("E16,E17,E19")
        If IsError(target.Value2) Then Err.Raise 5, , "Invalid calculated unit price in " & target.Address
        If Not IsNumeric(target.Value2) Then Err.Raise 5, , "Missing calculated price in " & target.Address
        If target.Value2 <= 0 Then Err.Raise 5, , "Nonpositive price in " & target.Address
    Next
    Exit Sub
Rollback:
    problem = Err.Description
    For j = 0 To changed - 1
        calc.Cells(targetRows(j), 4).Formula = old(j)
    Next
    Application.CalculateFullRebuild
    Err.Raise 5, , problem
End Sub

Public Sub RefreshLatestRates()
    On Error GoTo Failed
    UpdateHybridRates ThisWorkbook.Worksheets(HybridTab)
    MsgBox "Refreshed the selected panel, inverter and battery rates.", vbInformation
    Exit Sub
Failed:
    MsgBox Err.Description, vbExclamation, "Live rate refresh"
End Sub
