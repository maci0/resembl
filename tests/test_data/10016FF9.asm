; ---- 10016FF9 ----
?_2595:
    push ebx
    mov bl, byte [?_5386]
    push ebp
    mov bp, word [?_5384]
    push edi
    mov edi, dword [?_5383]
?_2596: mov dl, byte [?_5536]
    test dl, dl
    jz ?_2597
    mov cl, 1
?_2597: mov dl, byte [?_5382]
    cmp dl, -1
    jz ?_2598
    cmp byte [eax], dl
    jne ?_2605
    mov cl, 1
?_2598: cmp edi, -1
    jz ?_2599
    cmp dword [eax+1H], edi
    jne ?_2605
    mov cl, 1
?_2599:
    cmp bp, 32767
    jz ?_2600
    cmp word [eax+25H], bp
    jnz ?_2605
    mov cl, 1
?_2600: mov dx, word [?_5385]
    cmp dx, 32767
    jz ?_2601
    cmp word [eax+27H], dx
    jnz ?_2605
    mov cl, 1
?_2601: cmp bl, -1
    jz ?_2602
    xor edx, edx
    mov ebp, dword [?_5668]
    mov dl, byte [eax]
    add ebp, edx
    lea ecx, [edx+edx*2]
    shl ecx, 4
    add ecx, edx
    lea ecx, [ecx+ecx*2]
    mov dl, byte [ebp+ecx*4]
    mov bp, word [?_5384]
    cmp dl, bl
    sete cl
?_2602: mov edx, dword [?_5538]
    inc edx
    test cl, cl
    mov dword [?_5538], edx
    jnz ?_2604
?_2603: add eax, 169
    cmp eax, esi
    mov dword [?_5545], eax
    jnc ?_2607
    cmp byte [eax], 0
    jz ?_2603
?_2604: cmp eax, esi
    jnc ?_2606
    test cl, cl
    je ?_2596
    pop edi
    pop ebp
    pop ebx
    pop esi
    ret
?_2605: xor cl, cl
    jmp ?_2602
?_2606: test cl, cl
    jnz ?_2608
?_2607: xor eax, eax
    mov dword [?_5545], eax
?_2608: pop edi
    pop ebp
    pop ebx
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
