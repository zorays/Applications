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
    If inputs.Range("AA1").Value2 = "AI catalog quote" Then
        AIRefresh page
    ElseIf page.Name = HybridTab Then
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
    If ThisWorkbook.Worksheets("Input").Range("AA1").Value2 = "AI catalog quote" Then
        AIRefresh ActiveSheet
    Else
        UpdateHybridRates ThisWorkbook.Worksheets(HybridTab)
    End If
    MsgBox "Refreshed the selected panel, inverter and battery rates.", vbInformation
    Exit Sub
Failed:
    MsgBox Err.Description, vbExclamation, "Live rate refresh"
End Sub

' The original workbook is the template. Each AI parse creates a separate working copy.
Public Sub ParseQuoteWithAI()
    Dim source As Workbook, quote As Workbook, raw As String, result As String
    Dim output As String, layout As String, inputs As Worksheet, reason As String
    On Error GoTo Failed
    Set source = ThisWorkbook
    If source.Worksheets("Input").Range("AA1").Value2 = "AI catalog quote" Then Err.Raise 5, , "Start a fresh quote from your master workbook."
    raw = CStr(source.Worksheets("Parse").Range("A1").Value2)
    If Len(Trim$(raw)) = 0 Then Err.Raise 5, , "Paste the enquiry into Parse!A1."
    result = AIHelper(source, raw, False)
    output = source.Path & Application.PathSeparator & "AI-Quote-" & Format$(Now, "yyyymmdd-hhnnss") & ".xlsb"
    If Len(Dir$(output)) > 0 Then Err.Raise 5, , "A quote with this filename already exists."
    source.SaveCopyAs output
    Set quote = Workbooks.Open(output, UpdateLinks:=0)
    Set inputs = quote.Worksheets("Input")
    If Application.CountA(inputs.Range("AA1:AM6")) > 0 Then Err.Raise 5, , "Input!AA1:AM6 is in use."
    inputs.Range("B5").ClearContents
    quote.Worksheets("Parse").Range("B1").ClearContents
    Application.Run "'" & Replace(quote.Name, "'", "''") & "'!ParseLeadForm"
    If Len(inputs.Range("B5").Value2) = 0 Or InStr(1, CStr(quote.Worksheets("Parse").Range("B1").Value2), "Parsed successfully", vbTextCompare) = 0 Then Err.Raise 5, , "The workbook's form parser did not complete."
    Select Case LCase$(CStr(inputs.Range("A8").Value2))
        Case "hybrid": layout = HybridTab
        Case "on": layout = "PV_On_Grid_Solar_Solution"
        Case Else: Err.Raise 5, , "This system type needs a supported hybrid or on-grid layout."
    End Select
    inputs.Range("AA1").Value2 = "AI catalog quote"
    inputs.Range("AB1").Value2 = inputs.Range("B5").Value2
    inputs.Range("AC1").NumberFormat = "@"
    inputs.Range("AC1").Value2 = raw
    inputs.Range("AA2:AK2").Value = Array("Component", "Catalog ID", "SKU", "Product", "W or Wh", "PKR / piece", "Rate basis", "Rate updated", "Requested qty", "PV input W", "Requested text")
    AIApply quote, result
    quote.Worksheets(layout).Activate
    Application.CalculateFullRebuild
    quote.Save
    MsgBox "Quote prepared. Review selected products in Input!AA3:AK5 and the system sheet. Unspecified equipment follows the workbook defaults.", vbInformation
    Exit Sub
Failed:
    reason = Err.Description
    On Error Resume Next
    If Not quote Is Nothing Then
        quote.Close False
        Kill output
    End If
    MsgBox reason, vbExclamation, "AI quote parser"
End Sub

Private Function AIHelper(ByVal wb As Workbook, ByVal payload As String, ByVal refresh As Boolean) As String
    Dim fs As Object, shell As Object, handle As Object, src As String, dest As String
    Dim helper As String, cmd As String, result As Long, msg As String, q As String
    On Error GoTo Failed
    Set fs = CreateObject("Scripting.FileSystemObject")
    Set shell = CreateObject("WScript.Shell")
    helper = fs.BuildPath(wb.Path, "quote_ai.py")
    If Not fs.FileExists(helper) Then Err.Raise 5, , "Put quote_ai.py next to the workbook."
    src = fs.BuildPath(fs.GetSpecialFolder(2), fs.GetTempName())
    dest = fs.BuildPath(fs.GetSpecialFolder(2), fs.GetTempName())
    Set handle = fs.CreateTextFile(src, True, True)
    handle.Write payload
    handle.Close
    q = Chr$(34)
    cmd = "py -3 " & q & helper & q & " " & q & src & q & " " & q & dest & q
    If refresh Then cmd = cmd & " refresh"
    result = shell.Run(cmd, 1, True)
    If Not fs.FileExists(dest) Then Err.Raise 5, , "Python did not return a result. Check the Windows py -3 command."
    Set handle = fs.OpenTextFile(dest, 1, False, -1)
    AIHelper = handle.ReadAll
    handle.Close
    If result <> 0 Or Left$(AIHelper, 6) = "ERROR" & vbTab Then Err.Raise 5, , Mid$(AIHelper, 7)
    fs.DeleteFile src
    fs.DeleteFile dest
    Exit Function
Failed:
    msg = Err.Description
    On Error Resume Next
    handle.Close
    If fs.FileExists(src) Then fs.DeleteFile src
    If fs.FileExists(dest) Then fs.DeleteFile dest
    On Error GoTo 0
    Err.Raise 5, , msg
End Function

Private Sub AIApply(ByVal wb As Workbook, ByVal result As String)
    Dim inp As Worksheet, calc As Worksheet, page As Worksheet, line As Variant, v As Variant
    Dim r As Long, col As Long, eq As String, n As Long, hybrid As Boolean
    Dim sheets As Variant, rr As Variant, costCol As String, qtyCol As String, k As Long
    Set inp = wb.Worksheets("Input")
    Set calc = wb.Worksheets("Calculations")
    hybrid = LCase$(CStr(inp.Range("A8").Value2)) = "hybrid"
    If hybrid Then
        sheets = Array(HybridTab, "PV_Hybrid_Solar_Solution")
    Else
        sheets = Array("PV_On_Grid_Solar_Solution", "PV_On_Grid_Solar_Without_Net")
    End If
    For Each line In Split(Replace(result, vbCr, ""), vbLf)
        v = Split(line, vbTab)
        If UBound(v) <> 10 Then Err.Raise 5, , "Invalid catalog selection."
        Select Case v(0)
            Case "panel": r = 3
            Case "inverter": r = 4
            Case "battery": r = 5
            Case Else: Err.Raise 5, , "Unknown product type."
        End Select
        For col = 0 To 10
            With inp.Cells(r, 27 + col)
                If (col = 4 Or col = 5 Or col = 8 Or col = 9) And v(col) <> "" Then
                    .NumberFormat = "General"
                    .Value2 = Val(v(col))
                Else
                    .NumberFormat = "@"
                    .Value2 = CStr(v(col))
                End If
            End With
        Next
        eq = "=Input!"
        Select Case r
            Case 3
                inp.Range("D7").Formula = "=AE3"
                calc.Range("B38").Formula = eq & "AE3"
                If v(8) <> "" Then
                    calc.Range("B45").Formula = eq & "AI3"
                    calc.Range("C45").Formula = eq & "AI3"
                End If
            Case 4
                If hybrid Then
                    calc.Range("C46").Formula = eq & "AD4"
                    calc.Range("F45").Formula = eq & "AE4"
                    calc.Range("C47").Formula = eq & "AJ4"
                    If v(8) <> "" Then calc.Range("B46").Formula = eq & "AI4"
                Else
                    calc.Range("B55").Formula = eq & "AD4"
                    calc.Range("D55").Formula = eq & "AJ4"
                    If v(8) <> "" Then calc.Range("C55").Formula = eq & "AI4"
                End If
            Case 5
                If Not hybrid Then Err.Raise 5, , "Battery requested on an on-grid form. Choose a hybrid system."
                inp.Range("D8").Formula = "=AE5"
                If v(8) <> "" Then inp.Range("B16").Formula = "=AI5"
        End Select
        For k = 0 To 1
            Set page = wb.Worksheets(sheets(k))
            costCol = "E"
            qtyCol = "C"
            If hybrid Then
                If k = 0 Then rr = Array(16, 17, 19) Else rr = Array(11, 12, 14)
            Else
                rr = Array(17, 18)
                If k = 0 Then
                    costCol = "G"
                    qtyCol = "E"
                End If
            End If
            n = rr(r - 3)
            page.Range("B" & n).Formula = eq & "AD" & r
            page.Range(costCol & n).Formula = "=Input!AF" & r & "/Calculations!$C$1"
            If v(8) <> "" Then page.Range(qtyCol & n).Formula = eq & "AI" & r
        Next
    Next
    Application.CalculateFullRebuild
    If Len(inp.Range("AB4").Value2) > 0 Then
        Dim issued As Worksheet, panels As Long, inverters As Long, countCol As String
        Set issued = wb.Worksheets(sheets(0))
        If hybrid Then
            panels = 16
            inverters = 17
            countCol = "C"
        Else
            panels = 17
            inverters = 18
            countCol = "E"
        End If
        If issued.Range(countCol & panels).Value2 * calc.Range("B38").Value2 > _
            issued.Range(countCol & inverters).Value2 * inp.Range("AJ4").Value2 Then _
            Err.Raise 5, , "Selected PV array exceeds aggregate inverter PV input rating. Review the requested combination."
    End If
    inp.Range("AL2").Value2 = "Fetched (local)"
    inp.Range("AL3").Value = Now
End Sub

Private Sub AIRefresh(ByVal page As Worksheet)
    Dim inp As Worksheet, row As Long, col As Long, payload As String, fields(0 To 10) As String
    Set inp = ThisWorkbook.Worksheets("Input")
    If CStr(inp.Range("AB1").Value2) <> CStr(inp.Range("B5").Value2) Or _
       inp.Range("AC1").Value2 <> ThisWorkbook.Worksheets("Parse").Range("A1").Value2 Then Err.Raise 5, , "Enquiry changed. Parse a new quote from the master."
    If LCase$(CStr(inp.Range("A8").Value2)) = "hybrid" Then
        If page.Name <> HybridTab And page.Name <> "PV_Hybrid_Solar_Solution" Then Err.Raise 5, , "Select a supported hybrid quote sheet."
    Else
        If page.Name <> "PV_On_Grid_Solar_Solution" And page.Name <> "PV_On_Grid_Solar_Without_Net" Then Err.Raise 5, , "Select a supported on-grid quote sheet."
    End If
    For row = 3 To 5
        If inp.Cells(row, 27).Value2 <> "" Then
            For col = 0 To 10
                fields(col) = CStr(inp.Cells(row, 27 + col).Value2)
                If (col = 4 Or col = 5 Or col = 8 Or col = 9) And fields(col) <> "" Then fields(col) = Trim$(Str$(inp.Cells(row, 27 + col).Value2))
            Next
            If Len(payload) > 0 Then payload = payload & vbCrLf
            payload = payload & Join(fields, vbTab)
        End If
    Next
    AIApply ThisWorkbook, AIHelper(ThisWorkbook, payload, True)
End Sub
