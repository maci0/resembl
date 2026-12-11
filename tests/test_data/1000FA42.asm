; ---- 1000FA42 ----
?_1783:
    mov eax, dword [esi+1BH]
    cmp eax, -1
    jz ?_1784
    push eax
    call ?_2414
    add esp, 4
?_1784: lea eax, [edi+edi*2]
    lea eax, [eax+eax*4]
    lea edi, [eax+eax*8]
    shl edi, 2
    mov dword [?_5648+edi], 0
    mov byte [?_5633+edi], 13
    mov al, byte [esi+21H]
    test al, al
    jz ?_1785
    mov edx, dword [?_5634+edi]
    and eax, 0FFH
    push 1
    push eax
    push edx
    call ?_2524
    add esp, 12
?_1785: xor ecx, ecx
    mov cl, byte [esi+3H]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    mov ecx, dword [?_5634+edi]
    test ebp, ebp
    lea eax, [eax+eax*8]
    mov dword [?_5766+eax*4], ecx
    jz ?_1786
    lea edx, [?_5632+edi]
    mov byte [ebp], 1
    mov byte [ebp+1H], 1
    mov dword [ebp+6H], edx
?_1786: pop edi
    pop esi
    xor eax, eax
    pop ebp
    ret
    nop
