; ---- 1001A263 ----
?_3037:
    push edi
    push esi
    push dword [esp+18H]
    push dword [esp+18H]
    push dword [esp+18H]
    call ?_3400
    push esi
    mov edi, eax
    call ?_3370
    add esp, 20
    mov eax, edi
    pop edi
    pop esi
    ret
