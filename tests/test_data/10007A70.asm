; ---- 10007A70 ----
?_0788:
    push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+0B14H]
    lea ecx, [esi+8CH]
    push eax
    push ecx
    push esi
    call ?_0791
    mov edx, dword [esi+0B20H]
    lea eax, [esi+980H]
    push edx
    push eax
    push esi
    call ?_0791
    lea ecx, [esi+0B28H]
    push ecx
    push esi
    call ?_0744
    add esp, 32
    mov eax, 18
?_0789: xor edx, edx
    mov dl, byte [?_4896+eax]
    cmp word [esi+edx*4+0A76H], 0
    jnz ?_0790
    dec eax
    cmp eax, 3
    jge ?_0789
?_0790: mov edx, dword [esi+16A0H]
    lea ecx, [eax+eax*2+11H]
    add edx, ecx
    mov dword [esi+16A0H], edx
    pop esi
    ret
    nop
