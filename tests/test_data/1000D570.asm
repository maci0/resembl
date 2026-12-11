; ---- 1000D570 ----
?_1483:
    mov eax, dword [?_5380]
    push ebx
    push esi
    push edi
    mov edi, dword [esp+10H]
    mov dword [edi+10H], eax
    call ?_3297
    mov ecx, dword [edi+22H]
    mov dword [edi+45H], eax
    push ecx
    call ?_3028
    mov ebx, dword [esp+18H]
    mov eax, ebx
    neg eax
    sbb eax, eax
    xor edx, edx
    mov dl, byte [edi+23H]
    xor ecx, ecx
    mov cl, byte [edi+1EH]
    push edx
    mov dx, word [edi+1CH]
    push 0
    push ecx
    mov ecx, dword [edi+18H]
    push 0
    push edx
    mov edx, dword [edi+14H]
    add eax, 7
    push ecx
    push edx
    push eax
    call ?_2844
    mov si, ax
    add esp, 36
    and esi, 0FFFFH
    cmp esi, 65535
    jnz ?_1484
    push 1
    push ?_5284
    push 10511
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    pop ebx
    ret
