; ---- 1001A1BB ----
?_3032:
    push esi
    mov esi, dword [esp+8H]
    push edi
    or edi, 0FFFFFFFFH
    test byte [esi+0CH], 0FFFFFF83H
    jz ?_3034
    push esi
    call ?_3174
    push esi
    mov edi, eax
    call ?_3383
    push dword [esi+10H]
    call ?_3374
    add esp, 12
    test eax, eax
    jge ?_3033
    or edi, 0FFFFFFFFH
    jmp ?_3034
?_3033: mov eax, dword [esi+1CH]
    test eax, eax
    jz ?_3034
    push eax
    call ?_3158
    and dword [esi+1CH], 00H
    pop ecx
?_3034: and dword [esi+0CH], 00H
    mov eax, edi
    pop edi
    pop esi
    ret
