; ---- 10015400 ----
?_2360:
    sub esp, 8
    xor ecx, ecx
    lea eax, [esp]
    push esi
    mov esi, dword [esp+14H]
    push eax
    mov cl, byte [esi]
    push ecx
    call ?_2341
    movzx dx, byte [esi+65H]
    add esp, 8
    cmp dx, word [esp+4H]
    jnc ?_2362
    mov edx, dword [esp+10H]
    mov ecx, dword [edx+170H]
    test ecx, ecx
    jz ?_2361
    mov al, byte [ecx+65H]
    test al, al
    jbe ?_2361
    dec al
    mov byte [ecx+65H], al
?_2361: mov dword [edx+170H], esi
    mov al, byte [esi+65H]
    inc al
    mov byte [esi+65H], al
?_2362: pop esi
    add esp, 8
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
