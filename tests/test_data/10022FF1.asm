; ---- 10022FF1 ----
?_4781:
    push ebp
    mov ebp, esp
    sub esp, 36
    push ebx
    mov ebx, dword [ebp+0CH]
    push esi
    mov esi, dword [ebp+8H]
    mov cx, word [ebx+0AH]
    xor eax, eax
    push edi
    mov dword [ebp-14H], eax
    mov dword [ebp-24H], eax
    mov dword [ebp-20H], eax
    mov dword [ebp-1CH], eax
    mov ax, word [esi+0AH]
    mov edi, ecx
    mov edx, 32767
    xor edi, eax
    and eax, edx
    and ecx, edx
    and edi, 8000H
    cmp ax, 32767
    lea edx, [ecx+eax]
    mov dword [ebp+8H], edx
    jnc ?_4803
    cmp cx, 32767
    jnc ?_4803
    cmp dx, -16387
    ja ?_4803
    cmp dx, 16319
    ja ?_4782
    xor eax, eax
    jmp ?_4785
?_4782: test ax, ax
    mov edx, 2147483647
    jnz ?_4783
    inc dword [ebp+8H]
    test dword [esi+8H], edx
    jnz ?_4783
    xor eax, eax
    cmp dword [esi+4H], eax
    jnz ?_4784
    cmp dword [esi], eax
    jnz ?_4784
    jmp ?_4802
?_4783: xor eax, eax
?_4784: cmp cx, ax
    jnz ?_4786
    inc dword [ebp+8H]
    test dword [ebx+8H], edx
    jnz ?_4786
    cmp dword [ebx+4H], eax
    jnz ?_4786
    cmp dword [ebx], eax
    jnz ?_4786
?_4785: mov dword [esi+8H], eax
    mov dword [esi+4H], eax
    mov dword [esi], eax
    jmp ?_4804
?_4786: mov dword [ebp-10H], eax
    lea eax, [ebp-20H]
    mov dword [ebp-4H], eax
    mov dword [ebp+0CH], 5
?_4787: mov eax, dword [ebp-10H]
    add eax, eax
    cmp dword [ebp+0CH], 0
    jle ?_4790
    add eax, esi
    lea ecx, [ebx+8H]
    mov dword [ebp-8H], eax
    mov eax, dword [ebp+0CH]
    mov dword [ebp-0CH], ecx
    mov dword [ebp-18H], eax
?_4788: mov eax, dword [ebp-8H]
    mov ecx, dword [ebp-0CH]
    movzx eax, word [eax]
    movzx ecx, word [ecx]
    imul eax, ecx
    mov ecx, dword [ebp-4H]
    add ecx, -4
    push ecx
    push eax
    push dword [ecx]
    call ?_4612
    add esp, 12
    test eax, eax
    jz ?_4789
    mov eax, dword [ebp-4H]
    inc word [eax]
?_4789: add dword [ebp-8H], 2
    sub dword [ebp-0CH], 2
    dec dword [ebp-18H]
    jnz ?_4788
?_4790: add dword [ebp-4H], 2
    inc dword [ebp-10H]
    dec dword [ebp+0CH]
    cmp dword [ebp+0CH], 0
    jg ?_4787
    add dword [ebp+8H], 49154
    cmp word [ebp+8H], 0
    jle ?_4793
?_4791: test byte [ebp-19H], 0FFFFFF80H
    jnz ?_4792
    lea eax, [ebp-24H]
    push eax
    call ?_4618
    add dword [ebp+8H], 65535
    pop ecx
    cmp word [ebp+8H], 0
    jg ?_4791
?_4792: cmp word [ebp+8H], 0
    jg ?_4796
?_4793: add dword [ebp+8H], 65535
    cmp word [ebp+8H], 0
    jge ?_4796
    movsx eax, word [ebp+8H]
    neg eax
    add dword [ebp+8H], eax
    mov ebx, eax
?_4794: test byte [ebp-24H], 01H
    jz ?_4795
    inc dword [ebp-14H]
?_4795: lea eax, [ebp-24H]
    push eax
    call ?_4619
    dec ebx
    pop ecx
    jnz ?_4794
    cmp dword [ebp-14H], 0
    jz ?_4796
    or byte [ebp-24H], 01H
?_4796:
    cmp word [ebp-24H], -32768
    ja ?_4797
    mov eax, dword [ebp-24H]
    and eax, 1FFFFH
    cmp eax, 98304
    jnz ?_4801
?_4797: cmp dword [ebp-22H], -1
    jnz ?_4800
    and dword [ebp-22H], 00H
    cmp dword [ebp-1EH], -1
    jnz ?_4799
    and dword [ebp-1EH], 00H
    cmp word [ebp-1AH], -1
    jnz ?_4798
    inc dword [ebp+8H]
    mov word [ebp-1AH], -32768
    jmp ?_4801
?_4798: inc word [ebp-1AH]
    jmp ?_4801
?_4799: inc dword [ebp-1EH]
    jmp ?_4801
?_4800: inc dword [ebp-22H]
?_4801: mov eax, dword [ebp+8H]
    cmp ax, 32767
    jnc ?_4803
    mov cx, word [ebp-22H]
    or eax, edi
    mov word [esi], cx
    mov ecx, dword [ebp-20H]
    mov dword [esi+2H], ecx
    mov ecx, dword [ebp-1CH]
    mov dword [esi+6H], ecx
?_4802: mov word [esi+0AH], ax
    jmp ?_4804
?_4803: neg di
    sbb edi, edi
    and dword [esi+4H], 00H
    and edi, 80000000H
    add edi, 2147450880
    and dword [esi], 00H
    mov dword [esi+8H], edi
?_4804: pop edi
    pop esi
    pop ebx
    leave
    ret
