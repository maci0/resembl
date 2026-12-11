; ---- 1001AFF0 ----
?_3222:
    mov ecx, dword [esp+8H]
    push edi
    push ebx
    push esi
    mov dl, byte [ecx]
    mov edi, dword [esp+10H]
    test dl, dl
    jz ?_3231
    mov dh, byte [ecx+1H]
    test dh, dh
    jz ?_3229
?_3223: mov esi, edi
    mov ecx, dword [esp+14H]
    mov al, byte [edi]
    inc esi
    cmp al, dl
    jz ?_3227
    test al, al
    jz ?_3226
?_3224: mov al, byte [esi]
    inc esi
?_3225: cmp al, dl
    jz ?_3227
    test al, al
    jnz ?_3224
?_3226: pop esi
    pop ebx
    pop edi
    xor eax, eax
    ret
?_3227: mov al, byte [esi]
    inc esi
    cmp al, dh
    jnz ?_3225
    lea edi, [esi-1H]
?_3228: mov ah, byte [ecx+2H]
    test ah, ah
    jz ?_3230
    mov al, byte [esi]
    add esi, 2
    cmp al, ah
    jnz ?_3223
    mov al, byte [ecx+3H]
    test al, al
    jz ?_3230
    mov ah, byte [esi-1H]
    add ecx, 2
    cmp al, ah
    jz ?_3228
    jmp ?_3223
?_3229: xor eax, eax
    pop esi
    pop ebx
    pop edi
    mov al, dl
    jmp ?_3211
?_3230: lea eax, [edi-1H]
    pop esi
    pop ebx
    pop edi
    ret
