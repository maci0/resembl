; ---- 10002FFF ----
?_0222:
    mov al, byte [?_5101]
    mov ecx, dword [?_5100]
    mov byte [esp+20H], al
    mov al, byte [?_5099]
    mov dword [esp+1CH], ecx
    mov ecx, dword [?_5098]
    mov byte [esp+28H], al
    mov eax, dword [esi+10H]
    mov dword [esp+24H], ecx
    mov cl, byte [?_5513]
    test eax, eax
    mov dword [esp+14H], 0
    jnz ?_0223
    mov ecx, dword [edi+4H]
    mov dword [esi+10H], ecx
    jmp ?_0226
?_0223: cmp eax, dword [esi+0CH]
    jnz ?_0224
    mov eax, dword [edi+4H]
    mov dword [esi+10H], eax
    mov eax, dword [esi+18H]
    inc eax
    mov dword [esi+18H], eax
    jmp ?_0226
?_0224: lea eax, [esp+1CH]
    mov dword [esp+14H], eax
    mov eax, dword [esi+14H]
    test eax, eax
    jbe ?_0225
    cmp dword [esi+18H], 1
    ja ?_0225
    lea ecx, [esp+24H]
    dec eax
    mov dword [esp+14H], ecx
    mov ecx, dword [edi+4H]
    mov dword [esi+10H], ecx
    mov dword [esi+14H], eax
    jmp ?_0226
?_0225: test cl, cl
    je ?_0221
?_0226: mov eax, dword [edi+0CH]
    push eax
    push edx
    call ?_0229
    mov cx, word [?_5094]
    mov dl, byte [?_5095]
    mov ebx, dword [imp_WriteFile]
    mov ebp, eax
    mov ax, word [?_5097]
    add esp, 8
    mov word [esp+30H], ax
    mov eax, dword [esp+14H]
    test eax, eax
    mov word [esp+10H], cx
    mov byte [esp+12H], dl
    jz ?_0227
    lea ecx, [esp+18H]
    push 0
    push ecx
    mov edx, eax
    mov eax, dword [esi+4H]
    push 4
    push edx
    push eax
    call ebx
?_0227: mov edx, dword [edi]
    mov eax, dword [esi+4H]
    lea ecx, [esp+18H]
    push 0
    dec edx
    push ecx
    add edi, 16
    push edx
    push edi
    push eax
    call ebx
    test ebp, ebp
    jz ?_0228
    mov eax, dword [esi+4H]
    lea ecx, [esp+18H]
    push 0
    push ecx
    lea edx, [esp+38H]
    push 1
    push edx
    push eax
    call ebx
    mov edx, dword [ebp]
    mov eax, dword [esi+4H]
    lea ecx, [esp+18H]
    push 0
    dec edx
    push ecx
    add ebp, 4
    push edx
    push ebp
    push eax
    call ebx
?_0228: mov eax, dword [esi+4H]
    lea ecx, [esp+18H]
    push 0
    push ecx
    lea edx, [esp+18H]
    push 2
    push edx
    push eax
    call ebx
    pop edi
    pop esi
    pop ebp
    mov al, 1
    pop ebx
    add esp, 28
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
