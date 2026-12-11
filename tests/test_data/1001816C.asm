; ---- 1001816C ----
?_2772:
    mov eax, 2
    ret
ALIGN 4
?_2773:
    dd ?_2771
    dd ?_2772
?_2774: db 00H, 00H, 00H, 00H, 01H, 01H, 00H, 00H
    db 00H, 00H, 00H, 00H, 01H, 01H, 00H, 00H
    db 00H, 00H, 00H, 00H, 00H, 00H, 00H, 00H
    db 01H, 01H, 90H, 90H, 90H, 90H, 90H, 90H
    db 90H, 90H, 90H, 90H
?_2775: mov eax, dword [esp+4H]
    push esi
    push edi
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea esi, [eax+eax*8]
    xor eax, eax
    shl esi, 2
    mov al, byte [?_5646+esi]
    push eax
    call ?_2778
    mov edi, dword [esp+14H]
    add esp, 4
    cmp eax, edi
    jnz ?_2776
    xor eax, eax
    pop edi
    mov al, byte [?_5646+esi]
    pop esi
    ret
?_2776: lea ecx, [?_5632+esi]
    push ecx
    call ?_2821
    add esp, 4
    test eax, eax
    jnz ?_2777
    pop edi
    pop esi
    ret
?_2777: xor edx, edx
    mov dl, byte [eax+edi+74H]
    pop edi
    mov eax, edx
    pop esi
    ret
ALIGN 16
?_2778: mov eax, dword [esp+4H]
    cmp eax, 94
    ja ?_2795
    xor ecx, ecx
    mov cl, byte [?_2797+eax]
    jmp near [?_2796+ecx*4]
?_2779: mov eax, 11
    ret
?_2780: mov eax, 9
    ret
?_2781: mov eax, 7
    ret
?_2782: mov eax, 6
    ret
?_2783: mov eax, 8
    ret
?_2784: mov eax, 16
    ret
?_2785: mov eax, 5
    ret
?_2786: mov eax, 12
    ret
?_2787: mov eax, 1
    ret
?_2788: mov eax, 10
    ret
?_2789: mov eax, 2
    ret
?_2790: mov eax, 3
    ret
?_2791: mov eax, 4
    ret
?_2792: mov eax, 13
    ret
?_2793: mov eax, 15
    ret
?_2794: mov eax, 14
    ret
