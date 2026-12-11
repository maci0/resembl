; ---- 1001ADD6 ----
?_3185:
    push esi
    mov esi, dword [esp+0CH]
    push edi
    push esi
    call ?_3366
    dec dword [esi+4H]
    pop ecx
    js ?_3186
    mov ecx, dword [esi]
    mov al, byte [esp+0CH]
    movzx edi, al
    mov byte [ecx], al
    inc dword [esi]
    jmp ?_3187
?_3186: push esi
    push dword [esp+10H]
    call ?_3427
    pop ecx
    mov edi, eax
    pop ecx
?_3187: push esi
    call ?_3370
    pop ecx
    mov eax, edi
    pop edi
    pop esi
    ret
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
