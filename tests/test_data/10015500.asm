; ---- 10015500 ----
?_2368:
    push ebx
    mov bl, byte [esp+8H]
    test bl, 01H
    jz ?_2369
    mov eax, dword [esp+10H]
    push eax
    call ?_2343
    and eax, 0FFFFH
    add esp, 4
    cmp eax, 65535
    jz ?_2371
    test bl, 02H
    jz ?_2370
    lea ecx, [eax+eax*2]
    mov dl, byte [esp+18H]
    lea ecx, [ecx+ecx*4]
    lea ecx, [ecx+ecx*8]
    shl ecx, 2
    mov byte [?_5647+ecx], dl
    mov dl, byte [esp+14H]
    mov byte [?_5646+ecx], dl
    jmp ?_2370
?_2369: mov eax, dword [esp+18H]
    mov ecx, dword [esp+14H]
    mov edx, dword [esp+10H]
    and eax, 0FFH
    push 2
    and ecx, 0FFH
    push eax
    mov eax, dword [esp+14H]
    push ecx
    push 0
    push edx
    push -1
    push -1
    push eax
    call ?_2844
    add esp, 32
    and eax, 0FFFFH
?_2370: cmp eax, 65535
    jnz ?_2372
?_2371: push 1
    push ?_5375
    push 4733
    push ?_5374
    call ?_0267
    add esp, 16
    xor eax, eax
    pop ebx
    ret
