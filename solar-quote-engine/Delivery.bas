Attribute VB_Name = "QuoteDelivery"
Option Explicit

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
