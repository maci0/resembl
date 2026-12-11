; ---- 1000F815 ----
?_1766:
    mov al, byte [edi+1DH]
    test al, al
    jz ?_1767
    mov byte [esi+165H], al
?_1767: mov al, byte [edi+1EH]
    test al, al
    jz ?_1768
    mov byte [esi+164H], al
    jmp ?_1769
?_1768: mov byte [esi+164H], 0
?_1769: mov al, byte [edi+18H]
    mov byte [esi+2H], al
    mov eax, dword [esi+184H]
    test eax, eax
    jnz ?_1770
    test ebp, ebp
    jz ?_1770
    push ebp
    call ?_2363
    add esp, 4
?_1770: mov al, byte [edi+1DH]
    cmp al, 2
    jz ?_1771
    cmp al, 1
    jz ?_1771
    cmp al, 16
    jz ?_1771
    cmp al, 15
    jz ?_1771
    cmp al, 20
    jz ?_1771
    cmp al, 19
    jz ?_1771
    push esi
    call ?_1329
    mov eax, dword [eax]
    add esp, 4
    test eax, eax
    jz ?_1773
    mov ecx, dword [esi+4H]
    push 1
    push eax
    push ecx
    call ?_2572
    jmp ?_1772
?_1771: push esi
    call ?_1329
    mov ecx, dword [eax]
    add esp, 4
    test ecx, ecx
    jnz ?_1773
    mov edx, dword [esi+4H]
    push 1
    push 340
    push edx
    call ?_2524
?_1772: add esp, 12
?_1773: test ebp, ebp
    mov dword [esi+16CH], ebx
    jz ?_1774
    push ebp
    push esi
    call ?_2360
    add esp, 8
?_1774: mov ebp, dword [esi+1C8H]
    push esi
    and ebp, 0FFFFDFFFH
    mov dword [esi+174H], 0
    mov dword [esi+1C8H], ebp
    call ?_1265
    lea eax, [ebx+99H]
    lea ecx, [esi+1B4H]
    add esp, 4
    mov edx, dword [eax]
    mov dword [ecx], edx
    mov edx, dword [eax+4H]
    mov dword [ecx+4H], edx
    mov edx, dword [eax+8H]
    mov dword [ecx+8H], edx
    mov eax, dword [eax+0CH]
    mov dword [ecx+0CH], eax
    mov al, byte [edi+1EH]
    test al, al
    jz ?_1775
    mov ecx, dword [ebx+39H]
    mov dword [esi+1B8H], ecx
?_1775: mov eax, dword [esp+18H]
    test eax, eax
    jz ?_1776
    mov byte [eax], 1
    mov byte [eax+1H], 1
    mov dword [eax+6H], esi
?_1776: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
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
