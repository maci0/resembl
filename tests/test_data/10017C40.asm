; ---- 10017C40 ----
?_2723:
    mov eax, dword [?_5693]
    test eax, eax
    je ?_2751
    mov eax, dword [?_5668]
    test eax, eax
    je ?_2751
    mov eax, dword [?_5539]
    add eax, 64
    cmp eax, 20488
    jge ?_2751
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+14H]
    push edi
    mov edi, dword [esp+14H]
    push 1
    push esi
    mov ecx, dword [edi+1H]
    push ecx
    call ?_2524
    xor ecx, ecx
    mov ebx, eax
    mov cl, byte [edi]
    add esp, 12
    xor edi, edi
    mov dword [esp+18H], ebx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea edx, [eax+eax*2]
    mov eax, dword [?_5668]
    add eax, ecx
    lea ebp, [eax+edx*4]
    mov cx, word [ebp+23H]
    lea eax, [ebp+23H]
    and ecx, 7FFFH
    cmp ecx, esi
    jz ?_2725
?_2724: mov dx, word [eax+2H]
    add eax, 2
    and edx, 7FFFH
    inc edi
    cmp edx, esi
    jnz ?_2724
?_2725: inc edi
    cmp edi, 64
    jge ?_2729
?_2726: mov dx, word [ebp+edi*2+23H]
    test dx, dx
    jz ?_2729
    cmp dx, -1
    jz ?_2728
    mov esi, dword [?_5693]
    mov eax, edx
    and eax, 7FFFH
    mov ecx, eax
    shl ecx, 6
    add esi, ecx
    mov ecx, eax
    add ecx, esi
    mov cl, byte [ecx]
    cmp cl, 2
    jz ?_2727
    cmp cl, 6
    jz ?_2727
    test dh, 0FFFFFF80H
    jz ?_2728
    mov edx, dword [ebx+2H]
    push 1
    push eax
    push edx
    call ?_2524
    add esp, 12
    jmp ?_2728
?_2727: mov edi, 64
?_2728: inc edi
    cmp edi, 64
    jl ?_2726
?_2729: mov eax, dword [ebx+14H]
    push 42
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_2735
    mov ecx, dword [esp+14H]
    mov edx, dword [ecx+1H]
    mov dword [eax+0EH], 2
    mov dword [eax+6H], edx
    mov cl, byte [ebp+23DH]
    test cl, cl
    jnz ?_2730
    mov dl, byte [ebp+23EH]
    test dl, dl
    jnz ?_2730
    mov dl, byte [ebp+23FH]
    test dl, dl
    jz ?_2730
    mov byte [eax+1CH], dl
    jmp ?_2735
?_2730: cmp cl, 2
    jnc ?_2731
    mov ecx, 2
    jmp ?_2732
?_2731: and ecx, 0FFH
?_2732: mov byte [eax+1CH], cl
    mov cl, byte [ebp+23EH]
    cmp cl, 2
    jnc ?_2733
    mov ecx, 2
    jmp ?_2734
?_2733: and ecx, 0FFH
?_2734: mov byte [eax+1DH], cl
?_2735: mov eax, dword [ebx+14H]
    push 6
    push 278
    push 0
    push 2
    push eax
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_2742
    mov ecx, dword [ebx+2H]
    mov dword [eax+0EH], 2
    mov dword [eax+6H], ecx
    mov cl, byte [ebp+23DH]
    test cl, cl
    jnz ?_2737
    mov dl, byte [ebp+23EH]
    test dl, dl
    jnz ?_2737
    mov dl, byte [ebp+23FH]
    test dl, dl
    jz ?_2737
    cmp dl, 6
    jnc ?_2736
    mov edx, 6
    mov byte [eax+1CH], dl
    jmp ?_2742
?_2736: and edx, 0FFH
    mov byte [eax+1CH], dl
    jmp ?_2742
?_2737: cmp cl, 6
    jnc ?_2738
    mov ecx, 6
    jmp ?_2739
?_2738: and ecx, 0FFH
?_2739: mov byte [eax+1CH], cl
    mov cl, byte [ebp+23EH]
    cmp cl, 6
    jnc ?_2740
    mov ecx, 6
    jmp ?_2741
?_2740: and ecx, 0FFH
?_2741: mov byte [eax+1DH], cl
?_2742: mov ax, word [ebx]
    cmp ax, 146
    jc ?_2743
    cmp ax, 151
    jbe ?_2744
?_2743:
    cmp ax, 731
    jne ?_2750
?_2744: xor ecx, ecx
    push 278
    mov cl, byte [?_5532]
    push 0
    mov eax, ecx
    push 1
    shl eax, 4
    add eax, ecx
    lea edx, [eax+eax*4]
    mov eax, dword [ebx+14H]
    push eax
    lea esi, [ecx+edx*8]
    shl esi, 4
    add esi, ?_5667
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_2745
    mov byte [eax+1CH], 12
    mov byte [eax+1DH], 0
    mov dword [eax+0EH], 3
    jmp ?_2746
?_2745: push ?_5432
    call ?_0263
    add esp, 4
?_2746: mov ecx, dword [ebx+2H]
    push 1
    push 255
    push ecx
    call ?_2524
    add esp, 12
    xor ebp, ebp
    mov ebx, eax
    mov edi, ?_5376
    add esi, 4
?_2747: mov eax, dword [esp+18H]
    mov dx, word [esi+38H]
    cmp dx, word [eax]
    jnz ?_2749
    cmp dword [esi], 0
    jz ?_2749
    cmp ebp, 16
    push 1
    jge ?_2748
    mov edx, dword [ebx+2H]
    xor ecx, ecx
    mov cx, word [edi]
    push ecx
    push edx
    call ?_2524
    add esp, 12
    inc ebp
    jmp ?_2749
?_2748: push ?_5431
    push 5798
    push ?_5397
    call ?_0267
    add esp, 16
?_2749: add edi, 128
    add esi, 128
    cmp edi, ?_5377
    jl ?_2747
    mov ebx, dword [esp+18H]
?_2750: pop edi
    pop esi
    mov eax, ebx
    pop ebp
    pop ebx
    ret
